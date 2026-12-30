from datetime import date, datetime
from decimal import Decimal

import psycopg2
from sqlglot import exp, parse

from app.config import settings


class UnsafeQuery(ValueError):
    pass


def validate_select(query: str) -> str:
    statements = [statement for statement in parse(query, read="postgres") if statement is not None]
    if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.Union)):
        raise UnsafeQuery("Only one SELECT statement (CTEs allowed) is permitted.")
    root = statements[0]
    columns = list(root.find_all(exp.Column))
    if any(column.name.lower() == "password_hash" for column in columns):
        raise UnsafeQuery("Queries cannot access employees.password_hash.")
    private_columns = {"email", "phone", "address", "date_of_birth", "full_name", "contact_email"}
    blocked_columns = sorted({column.name.lower() for column in columns} & private_columns)
    if blocked_columns:
        raise UnsafeQuery("Queries cannot access personal contact or identity columns: " + ", ".join(blocked_columns) + ".")
    restricted_tables = {"employees", "patients", "branches", "suppliers"}
    restricted_aliases = set(restricted_tables)
    restricted_aliases.update(table.alias_or_name.lower() for table in root.find_all(exp.Table) if table.name.lower() in restricted_tables)
    projection_columns = [
        column
        for select in root.find_all(exp.Select)
        for projection in select.expressions
        for column in ([projection] if isinstance(projection, exp.Column) else projection.find_all(exp.Column))
    ]
    if any(column.name.lower() in restricted_aliases and not column.table for column in projection_columns):
        raise UnsafeQuery("Queries cannot return full rows from tables with contact or credential columns.")
    if any(
        isinstance(projection, exp.Star)
        or isinstance(projection, exp.Column) and isinstance(projection.this, exp.Star)
        for select in root.find_all(exp.Select)
        for projection in select.expressions
    ):
        raise UnsafeQuery("Use explicit column names; wildcard projections are not allowed.")
    if any(isinstance(node, exp.Into) for node in root.walk()):
        raise UnsafeQuery("SELECT INTO is not permitted.")
    if any(isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Merge)) for node in root.walk()):
        raise UnsafeQuery("Data-modifying statements are not permitted, including inside CTEs.")
    blocked_functions = {"pg_sleep", "pg_terminate_backend", "pg_cancel_backend", "pg_advisory_lock", "pg_advisory_xact_lock", "set_config"}
    if any((node.name.lower() if isinstance(node, exp.Anonymous) else node.sql_name().lower()) in blocked_functions for node in root.find_all(exp.Func)):
        raise UnsafeQuery("Session-control functions are not permitted.")
    return query.strip().rstrip(";").strip()


def _json_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _limited(query: str) -> str:
    return f"SELECT * FROM ({validate_select(query)}) AS _pharmacy_result LIMIT {settings.query_row_limit}"


def validate_schema_names(query: str) -> None:
    statements = parse(query, read="postgres")
    if not statements:
        raise UnsafeQuery("Query could not be parsed.")
    root = statements[0]
    cte_names = {cte.alias_or_name.lower() for cte in root.find_all(exp.CTE)}
    names = {table.name.lower() for table in root.find_all(exp.Table)} - cte_names
    if not names:
        return
    with psycopg2.connect(settings.pharmacy_database_url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
            table_names = {row[0].lower() for row in cursor.fetchall()}
            missing_tables = sorted(names - table_names)
            if missing_tables:
                raise UnsafeQuery("Unknown table(s): " + ", ".join(missing_tables))


def explain_query(query: str) -> list[str]:
    validate_schema_names(query)
    limited_query = _limited(query)
    with psycopg2.connect(settings.pharmacy_database_url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(f"SET LOCAL statement_timeout = '{settings.query_timeout_seconds * 1000}ms'")
            cursor.execute("EXPLAIN " + limited_query)
            return [row[0] for row in cursor.fetchall()]


def execute_query(query: str) -> tuple[list[str], list[dict]]:
    limited_query = _limited(query)
    with psycopg2.connect(settings.pharmacy_database_url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(f"SET LOCAL statement_timeout = '{settings.query_timeout_seconds * 1000}ms'")
            cursor.execute(limited_query)
            columns = [column.name for column in cursor.description]
            rows = [dict(zip(columns, (_json_value(value) for value in row))) for row in cursor.fetchall()]
    return columns, rows

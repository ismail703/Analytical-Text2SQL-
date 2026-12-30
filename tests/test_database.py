import pytest
from sqlglot.errors import ParseError

from app.database import UnsafeQuery, validate_select


def test_allows_select_and_cte():
    assert validate_select("SELECT COUNT(*) FROM sales;") == "SELECT COUNT(*) FROM sales"
    assert validate_select("WITH monthly AS (SELECT 1 AS n) SELECT n FROM monthly")


@pytest.mark.parametrize("query", [
    "DELETE FROM sales",
    "SELECT 1; SELECT 2",
    "SELECT password_hash FROM employees",
    "SELECT * FROM employees",
    "SELECT e FROM employees e",
    "SELECT row_to_json(e) FROM employees e",
    "SELECT id INTO new_table FROM employees",
    "SELECT pg_sleep(5)",
    "WITH deleted AS (DELETE FROM sales RETURNING *) SELECT * FROM deleted",
    "WITH updated AS (UPDATE sales SET total = 0 RETURNING *) SELECT * FROM updated",
    "WITH inserted AS (INSERT INTO sales (id) VALUES (1) RETURNING *) SELECT * FROM inserted",
    "SELECT email FROM patients",
    "SELECT full_name, phone AS contact FROM patients",
    "SELECT date_of_birth FROM patients ORDER BY date_of_birth",
    "SELECT p FROM patients p",
    "SELECT row_to_json(p) FROM patients p",
    "SELECT row_to_json(b) FROM branches b",
])
def test_rejects_unsafe_queries(query):
    with pytest.raises((UnsafeQuery, ParseError)):
        validate_select(query)


def test_does_not_reject_count_star():
    assert validate_select("SELECT COUNT(*) AS sale_count FROM sales")
    assert validate_select("SELECT insurance_provider, COUNT(*) AS patients FROM patients GROUP BY insurance_provider ORDER BY patients DESC")
    assert validate_select("SELECT b.name, b.city FROM branches b")

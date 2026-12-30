import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLES = {
    "branches": ("Stores pharmacy branch locations.", [
        ("id", "Unique branch identifier", "INTEGER", "1"), ("name", "Branch name", "TEXT", "Atlas Pharmacy — Maarif"), ("city", "Branch city", "TEXT", "Casablanca"), ("address", "Street address", "TEXT", "12 Rue Al Massira"), ("phone", "Branch phone number", "TEXT", "+212522000001"), ("opened_at", "Date the branch opened", "DATE", "2018-03-12")], []),
    "employees": ("Stores pharmacy staff assigned to a branch. Authentication data is excluded from analytics context.", [
        ("id", "Unique employee identifier", "INTEGER", "1"), ("branch_id", "Assigned branch", "INTEGER", "1"), ("full_name", "Employee name", "TEXT", "Samira El Amrani"), ("role", "Job role", "TEXT", "Pharmacist"), ("license_number", "Pharmacist license; otherwise null", "TEXT", "PH-00001"), ("hired_at", "Hiring date", "DATE", "2021-06-01")], ["branch_id → branches.id"]),
    "patients": ("Stores registered pharmacy patients and their insurance details.", [
        ("id", "Unique identifier for the patient", "INTEGER", "1"), ("full_name", "Full name of the patient", "TEXT", "Alice Bennis"), ("email", "Contact email, must be unique", "TEXT", "alice.bennis0@email.com"), ("phone", "Contact phone number", "TEXT", "212643308443"), ("date_of_birth", "Patient date of birth", "DATE", "1990-05-14"), ("gender", "Patient gender", "TEXT", "F"), ("insurance_provider", "Insurance provider name or None", "TEXT", "CNSS"), ("created_at", "Date/time the patient record was created", "TIMESTAMP", "2024-07-26 05:37:08")], []),
    "categories": ("Medication therapeutic categories.", [("id", "Unique category identifier", "INTEGER", "1"), ("name", "Unique category name", "TEXT", "Antibiotics"), ("description", "Category description", "TEXT", "Medicines used to treat bacterial infections")], []),
    "suppliers": ("Medication manufacturers and distributors.", [("id", "Unique supplier identifier", "INTEGER", "1"), ("name", "Supplier company name", "TEXT", "Maghreb Pharma"), ("contact_email", "Supplier contact email", "TEXT", "sales@maghrebpharma.ma"), ("phone", "Supplier phone", "TEXT", "+212522100001"), ("country", "Supplier country", "TEXT", "Morocco")], []),
    "medications": ("Product catalog with categories, supplier, pricing and prescription requirements.", [("id", "Unique medication identifier", "INTEGER", "1"), ("category_id", "Therapeutic category", "INTEGER", "1"), ("supplier_id", "Product supplier", "INTEGER", "1"), ("sku", "Unique stock keeping unit", "TEXT", "MED-0001"), ("name", "Brand or product name", "TEXT", "Doliprane"), ("generic_name", "Generic ingredient", "TEXT", "Paracetamol"), ("form", "Dosage form", "TEXT", "Tablet"), ("strength", "Product strength or size", "TEXT", "500mg"), ("requires_prescription", "Whether a prescription is required", "BOOLEAN", "false"), ("unit_price", "Retail unit price in MAD", "NUMERIC(10,2)", "24.50"), ("cost_price", "Acquisition unit cost in MAD", "NUMERIC(10,2)", "14.00")], ["category_id → categories.id", "supplier_id → suppliers.id"]),
    "inventory": ("Batch-level stock by branch and medication, including expiry and reorder thresholds.", [("id", "Unique inventory lot identifier", "INTEGER", "1"), ("branch_id", "Stock-holding branch", "INTEGER", "1"), ("medication_id", "Stocked medication", "INTEGER", "1"), ("batch_number", "Supplier batch number", "TEXT", "B24001"), ("quantity_on_hand", "Current units in stock", "INTEGER", "84"), ("reorder_level", "Low-stock threshold", "INTEGER", "20"), ("expiry_date", "Batch expiry date", "DATE", "2027-03-31"), ("updated_at", "Last stock update", "TIMESTAMP", "2026-12-23 09:00:00")], ["branch_id → branches.id", "medication_id → medications.id"]),
    "prescriptions": ("Patient prescriptions and their issuing, expiry and status information.", [("id", "Unique prescription identifier", "INTEGER", "1"), ("patient_id", "Patient who received the prescription", "INTEGER", "1"), ("prescribing_doctor", "Prescribing clinician", "TEXT", "Dr. Nadia Amrani"), ("issued_date", "Prescription issue date", "DATE", "2025-02-14"), ("expiry_date", "Prescription expiry date", "DATE", "2025-05-14"), ("status", "Prescription status", "TEXT", "Filled"), ("notes", "Clinical or dispensing note", "TEXT", "Take with food")], ["patient_id → patients.id"]),
    "prescription_items": ("Medication and quantities prescribed for each prescription.", [("id", "Unique line identifier", "INTEGER", "1"), ("prescription_id", "Parent prescription", "INTEGER", "1"), ("medication_id", "Prescribed medication", "INTEGER", "1"), ("dosage_instructions", "How the medication should be taken", "TEXT", "One tablet twice daily"), ("quantity_prescribed", "Units prescribed", "INTEGER", "20"), ("refills_allowed", "Number of permitted refills", "INTEGER", "1")], ["prescription_id → prescriptions.id", "medication_id → medications.id"]),
    "sales": ("Completed and returned point-of-sale transactions, with branch, patient, employee and payment information.", [("id", "Unique sale identifier", "INTEGER", "1"), ("branch_id", "Selling branch", "INTEGER", "1"), ("patient_id", "Registered patient; null for walk-in", "INTEGER", "1"), ("employee_id", "Processing employee", "INTEGER", "1"), ("prescription_id", "Associated prescription; null for OTC", "INTEGER", "1"), ("sale_date", "Transaction timestamp", "TIMESTAMP", "2025-02-14 13:42:10"), ("payment_method", "Payment type", "TEXT", "Cash"), ("insurance_covered_amount", "Amount covered by insurance in MAD", "NUMERIC(10,2)", "40.00"), ("total_amount", "Gross sale amount in MAD, equal to sale item totals", "NUMERIC(10,2)", "128.50"), ("status", "Return status", "TEXT", "Completed")], ["branch_id → branches.id", "patient_id → patients.id", "employee_id → employees.id", "prescription_id → prescriptions.id"]),
    "sale_items": ("Medication lines sold in each transaction; line_total is quantity × unit price less discount.", [("id", "Unique sale line identifier", "INTEGER", "1"), ("sale_id", "Parent sale", "INTEGER", "1"), ("medication_id", "Medication sold", "INTEGER", "1"), ("quantity", "Units sold", "INTEGER", "2"), ("unit_price", "Price per unit in MAD", "NUMERIC(10,2)", "24.50"), ("discount", "Line discount in MAD", "NUMERIC(10,2)", "2.00"), ("line_total", "Extended line total in MAD", "NUMERIC(10,2)", "47.00")], ["sale_id → sales.id", "medication_id → medications.id"]),
    "returns": ("Returned quantities and refunds associated with original sale lines.", [("id", "Unique return identifier", "INTEGER", "1"), ("sale_id", "Original sale", "INTEGER", "1"), ("medication_id", "Returned medication", "INTEGER", "1"), ("quantity_returned", "Units returned", "INTEGER", "1"), ("refund_amount", "Refund in MAD", "NUMERIC(10,2)", "24.50"), ("reason", "Reason for return", "TEXT", "Damaged Packaging"), ("return_date", "Return timestamp", "TIMESTAMP", "2025-02-15 09:14:00")], ["sale_id → sales.id", "medication_id → medications.id"]),
}

CATEGORIES = ["Antibiotics", "Analgesics", "Cardiovascular", "Dermatology", "Vitamins", "Respiratory", "Gastrointestinal", "Diabetes", "Allergy", "Women’s Health", "Eye Care", "First Aid"]
UNIQUE = {
    "branches.city": ["Casablanca", "Rabat", "Marrakech", "Fes", "Tangier", "Agadir", "Meknes", "Oujda", "Kenitra", "Tetouan", "Safi", "El Jadida", "Beni Mellal", "Nador", "Mohammedia"],
    "employees.role": ["Pharmacist", "Pharmacy Technician", "Cashier", "Manager"],
    "patients.gender": ["M", "F", "Other"],
    "patients.insurance_provider": ["CNSS", "CNOPS", "AXA", "Wafa Assurance", "None"],
    "suppliers.country": ["Morocco", "France", "Spain", "Germany", "Belgium"],
    "categories.name": CATEGORIES,
    "medications.form": ["Tablet", "Capsule", "Syrup", "Injection", "Cream", "Inhaler", "Drops"],
    "medications.requires_prescription": ["true", "false"],
    "prescriptions.status": ["Active", "Filled", "Expired", "Cancelled"],
    "sales.payment_method": ["Cash", "Card", "Insurance", "Mixed"],
    "sales.status": ["Completed", "Partially Returned", "Returned"],
    "returns.reason": ["Expired", "Damaged Packaging", "Wrong Medication", "Adverse Reaction"],
}
EXAMPLES = [
    ("What is total sales revenue by month?", "SELECT date_trunc('month', sale_date)::date AS month, SUM(total_amount) AS revenue_mad FROM sales GROUP BY 1 ORDER BY 1"),
    ("Which branches had the most sales?", "SELECT b.name, b.city, SUM(s.total_amount) AS revenue_mad FROM sales s JOIN branches b ON b.id=s.branch_id GROUP BY b.id ORDER BY revenue_mad DESC LIMIT 10"),
    ("What are the best-selling medicines by units?", "SELECT m.name, SUM(si.quantity) AS units_sold FROM sale_items si JOIN medications m ON m.id=si.medication_id JOIN sales s ON s.id=si.sale_id WHERE s.status <> 'Returned' GROUP BY m.id ORDER BY units_sold DESC LIMIT 10"),
    ("How much was paid by insurance?", "SELECT SUM(insurance_covered_amount) AS insurance_covered_mad FROM sales"),
    ("Compare prescription and over-the-counter revenue.", "SELECT CASE WHEN prescription_id IS NULL THEN 'OTC' ELSE 'Prescription' END AS sale_type, SUM(total_amount) AS revenue_mad FROM sales GROUP BY 1 ORDER BY 1"),
    ("Which stock lots expire within 90 days?", "SELECT b.name AS branch, m.name AS medication, i.batch_number, i.quantity_on_hand, i.expiry_date FROM inventory i JOIN branches b ON b.id=i.branch_id JOIN medications m ON m.id=i.medication_id WHERE i.expiry_date BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '90 days' ORDER BY i.expiry_date LIMIT 100"),
    ("Which medicines are below reorder level?", "SELECT b.name AS branch, m.name AS medication, SUM(i.quantity_on_hand) AS stock, MAX(i.reorder_level) AS reorder_level FROM inventory i JOIN branches b ON b.id=i.branch_id JOIN medications m ON m.id=i.medication_id GROUP BY b.id,m.id HAVING SUM(i.quantity_on_hand) < MAX(i.reorder_level) ORDER BY stock LIMIT 100"),
    ("What is the monthly return rate by sale count?", "SELECT date_trunc('month', sale_date)::date AS month, COUNT(CASE WHEN status <> 'Completed' THEN 1 END)::numeric / NULLIF(COUNT(*),0) AS returned_sale_rate FROM sales GROUP BY 1 ORDER BY 1"),
    ("How many prescriptions are in each status?", "SELECT status, COUNT(*) AS prescription_count FROM prescriptions GROUP BY status ORDER BY prescription_count DESC"),
    ("Which categories generate the most revenue?", "SELECT c.name AS category, SUM(si.line_total) AS revenue_mad FROM sale_items si JOIN medications m ON m.id=si.medication_id JOIN categories c ON c.id=m.category_id GROUP BY c.id ORDER BY revenue_mad DESC"),
    ("What is average sale value by payment method?", "SELECT payment_method, ROUND(AVG(total_amount),2) AS average_sale_mad, COUNT(*) AS sales FROM sales GROUP BY payment_method ORDER BY average_sale_mad DESC"),
    ("Which suppliers provide the most medications?", "SELECT s.name, COUNT(m.id) AS medication_count FROM suppliers s LEFT JOIN medications m ON m.supplier_id=s.id GROUP BY s.id ORDER BY medication_count DESC LIMIT 10"),
    ("What is gross margin by category?", "SELECT c.name, ROUND(SUM(si.line_total - si.quantity*m.cost_price),2) AS gross_margin_mad FROM sale_items si JOIN medications m ON m.id=si.medication_id JOIN categories c ON c.id=m.category_id GROUP BY c.id ORDER BY gross_margin_mad DESC"),
    ("How many patients have each insurance provider?", "SELECT insurance_provider, COUNT(*) AS patients FROM patients GROUP BY insurance_provider ORDER BY patients DESC"),
    ("Which branches have the most active inventory?", "SELECT b.name, SUM(i.quantity_on_hand) AS units_on_hand FROM inventory i JOIN branches b ON b.id=i.branch_id GROUP BY b.id ORDER BY units_on_hand DESC LIMIT 15"),
    ("What is the prescription-to-OTC sales ratio?", "SELECT COUNT(*) FILTER (WHERE prescription_id IS NOT NULL)::numeric / NULLIF(COUNT(*) FILTER (WHERE prescription_id IS NULL),0) AS prescription_to_otc_ratio FROM sales"),
    ("Compare monthly revenue by city using a monthly summary.", "WITH monthly AS (SELECT branch_id, date_trunc('month', sale_date)::date AS month, SUM(total_amount) AS revenue_mad FROM sales GROUP BY branch_id, month) SELECT b.city, monthly.month, SUM(monthly.revenue_mad) AS revenue_mad FROM monthly JOIN branches b ON b.id=monthly.branch_id GROUP BY b.city, monthly.month ORDER BY monthly.month,b.city"),
]
DATE_RANGES = [("in 2024", "2024-01-01", "2025-01-01"), ("in 2025", "2025-01-01", "2026-01-01"), ("in 2026", "2026-01-01", "2026-12-24"), ("since January 2024", "2024-01-01", "2026-12-24")]
CITIES = ["Casablanca", "Rabat", "Marrakech", "Fes"]
COUNTRIES = ["Morocco", "France", "Spain", "Germany"]
PROVIDERS = ["CNSS", "CNOPS", "AXA", "None"]
FILTER_CATEGORIES = ["Antibiotics", "Respiratory", "Analgesics", "Vitamins"]


def add_filter(query, predicate):
    lower = query.lower()
    split_at = min((lower.find(clause) for clause in (" group by ", " order by ", " limit ") if lower.find(clause) >= 0), default=len(query))
    head, tail = query[:split_at], query[split_at:]
    head += (" AND " if " where " in head.lower() else " WHERE ") + predicate
    return head + tail


def main():
    table_dir = ROOT / "assets" / "tables"
    table_dir.mkdir(parents=True, exist_ok=True)
    redacted = {"email", "phone", "address", "date_of_birth", "full_name", "contact_email"}
    for table, (description, columns, fks) in TABLES.items():
        rows = "\n".join(f"| {name} | {desc} | {type_} | {'***' if name in redacted else example} |" for name, desc, type_, example in columns)
        foreign = "\n".join(f"- {fk}" for fk in fks) if fks else "This table has no foreign keys"
        primary = "id"
        content = f"# Table Name: {table}\n## Description:\n{description}\n\n## Columns:\n\n| column name | description | type | value example |\n|---|---|---|---|\n{rows}\n\n## Primary Key:\n- {primary}\n\n## Foreign Key:\n{foreign}\n"
        (table_dir / f"{table}.md").write_text(content, encoding="utf-8")
    unique = [{"table": key.split(".")[0], "column": key.split(".")[1], "value": value} for key, values in UNIQUE.items() for value in values]
    (ROOT / "assets" / "unique_values.json").write_text(json.dumps(unique, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    examples = []
    for question, query in EXAMPLES:
        lower = query.lower()
        if "from sales" in lower or "join sales" in lower:
            variants = [(f"{question} ({label})", query, f"{'s.' if 'sales s' in lower else ''}sale_date >= DATE '{start}' AND {'s.' if 'sales s' in lower else ''}sale_date < DATE '{end}'") for label, start, end in DATE_RANGES]
        elif "from prescriptions" in lower:
            variants = [(f"{question} ({label})", query, f"issued_date >= DATE '{start}' AND issued_date < DATE '{end}'") for label, start, end in DATE_RANGES]
        elif "expiry_date" in lower:
            variants = [(question.replace("within 90 days", f"within the next {days} days"), query.replace("INTERVAL '90 days'", f"INTERVAL '{days} days'"), "") for days in (30, 90, 180, 365)]
        elif "from patients" in lower:
            variants = [(f"How many patients are covered by {provider}?", query, f"insurance_provider = '{provider}'") for provider in PROVIDERS]
        elif "from suppliers" in lower:
            variants = [(f"{question.rsplit('?', 1)[0]} in {country}?", query, f"s.country = '{country}'") for country in COUNTRIES]
        elif "categories c" in lower:
            variants = [(f"{question.rsplit('?', 1)[0]} for {category}?", query, f"c.name = '{category}'") for category in FILTER_CATEGORIES]
        else:
            city_question = "Which medicines are below reorder level in {city}?" if "below reorder" in question.lower() else f"{question.rsplit('?', 1)[0]} in {{city}}?"
            variants = [(city_question.format(city=city), query, f"b.city = '{city}'") for city in CITIES]
        for variant_question, variant_query, predicate in variants:
            if predicate:
                variant_query = add_filter(variant_query, predicate)
            examples.append({"question": variant_question, "query": variant_query})
    (ROOT / "assets" / "few_shot_examples.json").write_text(json.dumps(examples, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

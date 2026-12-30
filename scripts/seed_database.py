import argparse
import hashlib
import json
import random
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261223
TODAY = date.fromisoformat(__import__("os").getenv("REFERENCE_DATE", "2026-12-23"))
random.seed(SEED)

CITIES = ["Casablanca", "Rabat", "Marrakech", "Fes", "Tangier", "Agadir", "Meknes", "Oujda", "Kenitra", "Tetouan", "Safi", "El Jadida", "Beni Mellal", "Nador", "Mohammedia"]
CATEGORIES = ["Antibiotics", "Analgesics", "Cardiovascular", "Dermatology", "Vitamins", "Respiratory", "Gastrointestinal", "Diabetes", "Allergy", "Women’s Health", "Eye Care", "First Aid"]
CATEGORY_NAMES = {
    "Antibiotics": ["Amoxicillin", "Azithromycin", "Cefixime", "Clavulanate"], "Analgesics": ["Paracetamol", "Ibuprofen", "Aspirin", "Diclofenac"],
    "Cardiovascular": ["Amlodipine", "Atorvastatin", "Bisoprolol", "Losartan"], "Dermatology": ["Hydrocortisone", "Clotrimazole", "Adapalene", "Mupirocin"],
    "Vitamins": ["Vitamin D3", "Vitamin C", "Magnesium", "Zinc"], "Respiratory": ["Salbutamol", "Ambroxol", "Cetirizine", "Dextromethorphan"],
    "Gastrointestinal": ["Omeprazole", "Loperamide", "Diosmectite", "Domperidone"], "Diabetes": ["Metformin", "Gliclazide", "Insulin", "Sitagliptin"],
    "Allergy": ["Loratadine", "Fexofenadine", "Mometasone", "Ketotifen"], "Women’s Health": ["Folic Acid", "Progesterone", "Iron", "Clotrimazole"],
    "Eye Care": ["Artificial Tears", "Timolol", "Tobramycin", "Sodium Hyaluronate"], "First Aid": ["Povidone Iodine", "Chlorhexidine", "Sterile Gauze", "Bepanthen"]}
BRANDS = ["AtlasCare", "MediMaroc", "PharmaPlus", "Santex", "NourMed", "RifPharma", "BioSanté", "Orion"]
FIRST = ["Youssef", "Samira", "Amine", "Nadia", "Karim", "Salma", "Mehdi", "Lina", "Omar", "Imane", "Hassan", "Meryem", "Anas", "Sara", "Rachid", "Aya"]
LAST = ["El Amrani", "Bennis", "Alaoui", "Tazi", "Idrissi", "Fassi", "Berrada", "Mansouri", "Chraibi", "Benjelloun", "Lahlou", "Belkadi"]
DOCTORS = ["Dr. Nadia Amrani", "Dr. Youssef Alaoui", "Dr. Samira Bennis", "Dr. Karim Tazi", "Dr. Salma Idrissi", "Dr. Amine Fassi"]


def batch(cur, sql, rows):
    if rows:
        execute_values(cur, sql, rows, page_size=1000)


START_DATE = date(2024, 1, 1)
DAYS = (TODAY - START_DATE).days
DATES = [START_DATE + timedelta(days=i) for i in range(DAYS + 1)]
DATE_WEIGHTS = [(1.7 if d.month in (12, 1, 2) else 1.0) * (1.25 if d.month in (3, 4, 5) else 1.0) * (0.6 + 0.4 * (d - START_DATE).days / max(DAYS, 1)) for d in DATES]


def sample_day():
    return random.choices(DATES, weights=DATE_WEIGHTS, k=1)[0]


def main():
    parser = argparse.ArgumentParser(description="Create the pharmacy schema and reproducible demo data.")
    parser.add_argument("--reset", action="store_true", help="clear existing pharmacy data before reseeding")
    args = parser.parse_args()
    admin_url = __import__("os").getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/pharmacy")
    with psycopg2.connect(admin_url) as conn:
        with conn.cursor() as cur:
            cur.execute((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
            occupied = " OR ".join(f"EXISTS (SELECT 1 FROM {table})" for table in ("branches", "employees", "patients", "categories", "suppliers", "medications", "inventory", "prescriptions", "prescription_items", "sales", "sale_items", "returns"))
            cur.execute(f"SELECT {occupied}")
            if cur.fetchone()[0] and not args.reset:
                raise RuntimeError("Pharmacy tables already contain data. Pass --reset to replace it.")
            cur.execute("TRUNCATE returns, sale_items, sales, prescription_items, prescriptions, inventory, medications, suppliers, categories, patients, employees, branches RESTART IDENTITY CASCADE")
            batch(cur, "INSERT INTO branches (name,city,address,phone,opened_at) VALUES %s", [(f"Atlas Pharmacy — {c}", c, f"{i+1} Avenue Mohammed V", f"+2125{i:02d}000001", date(2013 + i % 10, 1 + i % 12, 1 + i % 27)) for i, c in enumerate(CITIES)])
            roles = ["Manager", "Pharmacist", "Pharmacist", "Pharmacy Technician", "Pharmacy Technician", "Cashier", "Cashier", "Pharmacist"]
            employees = [(branch, f"{random.choice(FIRST)} {random.choice(LAST)}", role, f"PH-{branch:02d}-{n:02d}" if role == "Pharmacist" else None, hashlib.sha256(f"seed-only-{branch}-{n}".encode()).hexdigest(), date(2017 + random.randrange(10), 1 + random.randrange(12), 1 + random.randrange(27))) for branch in range(1, 16) for n, role in enumerate(roles, 1)]
            batch(cur, "INSERT INTO employees (branch_id,full_name,role,license_number,password_hash,hired_at) VALUES %s", employees)
            patients = [(f"{random.choice(FIRST)} {random.choice(LAST)}", f"patient{i}@example.test", f"+2126{random.randrange(100000000,999999999)}", date(1945 + random.randrange(65), 1 + random.randrange(12), 1 + random.randrange(27)), random.choices(["M", "F", "Other"], [0.48, 0.49, 0.03])[0], random.choices(["CNSS", "CNOPS", "AXA", "Wafa Assurance", "None"], [0.45, 0.22, 0.12, 0.11, 0.10])[0], datetime.combine(sample_day(), time(8 + random.randrange(12), random.randrange(60)))) for i in range(5000)]
            batch(cur, "INSERT INTO patients (full_name,email,phone,date_of_birth,gender,insurance_provider,created_at) VALUES %s", patients)
            batch(cur, "INSERT INTO categories (name,description) VALUES %s", [(name, f"{name} products and treatments") for name in CATEGORIES])
            batch(cur, "INSERT INTO suppliers (name,contact_email,phone,country) VALUES %s", [(f"{BRANDS[i % len(BRANDS)]} Distribution {i+1:02d}", f"contact{i+1}@supplier.example", f"+212522{100000+i:06d}", ["Morocco", "France", "Spain", "Germany", "Belgium"][i % 5]) for i in range(30)])
            categories = {name: i + 1 for i, name in enumerate(CATEGORIES)}
            medication_rows = []
            for i in range(400):
                category = CATEGORIES[i % len(CATEGORIES)]
                generic = CATEGORY_NAMES[category][(i // len(CATEGORIES)) % 4]
                price = Decimal(random.randrange(12, 450)) + Decimal(random.randrange(100)) / 100
                form = random.choice(["Tablet", "Capsule", "Syrup", "Injection", "Cream", "Inhaler", "Drops"])
                strength = random.choice(["250mg", "500mg", "10mg", "20mg", "100ml", "5mg/ml"])
                medication_rows.append((categories[category], 1 + i % 30, f"MED-{i+1:04d}", f"{random.choice(BRANDS)} {generic} {i+1:03d}", generic, form, strength, category in ("Antibiotics", "Cardiovascular", "Diabetes") or random.random() < 0.25, price, (price * Decimal(str(random.uniform(0.45, 0.72)))).quantize(Decimal("0.01"))))
            batch(cur, "INSERT INTO medications (category_id,supplier_id,sku,name,generic_name,form,strength,requires_prescription,unit_price,cost_price) VALUES %s", medication_rows)
            meds_by_category = {name: [i + 1 for i in range(400) if CATEGORIES[i % len(CATEGORIES)] == name] for name in CATEGORIES}
            inventory_rows = []
            for branch in range(1, 16):
                for medication in random.sample(range(1, 401), 160):
                    expiry = TODAY + timedelta(days=random.choices([-60, 15, 45, 180, 365, 700], [3, 5, 10, 24, 34, 24])[0])
                    inventory_rows.append((branch, medication, f"B{branch:02d}-{medication:04d}-{random.randrange(1000,9999)}", random.randrange(0, 260), random.randrange(20, 60), expiry, datetime.combine(TODAY, time(9, 0))))
            batch(cur, "INSERT INTO inventory (branch_id,medication_id,batch_number,quantity_on_hand,reorder_level,expiry_date,updated_at) VALUES %s", inventory_rows)
            prescription_map = [[] for _ in range(5001)]
            prescription_rows = []
            for i in range(20000):
                patient = 1 + random.randrange(5000)
                issued = sample_day()
                expires = issued + timedelta(days=90)
                status = "Expired" if expires < TODAY else random.choices(["Filled", "Active", "Cancelled"], [0.62, 0.33, 0.05])[0]
                prescription_rows.append((patient, random.choice(DOCTORS), issued, expires, status, random.choice([None, None, "Take with food", "Complete the full course"])))
                prescription_map[patient].append((i + 1, issued))
            batch(cur, "INSERT INTO prescriptions (patient_id,prescribing_doctor,issued_date,expiry_date,status,notes) VALUES %s", prescription_rows)
            rx_items = []
            for prescription_id in range(1, 20001):
                for n in range(2 if prescription_id % 4 else 3):
                    rx_items.append((prescription_id, 1 + random.randrange(400), random.choice(["One tablet twice daily", "One capsule each morning", "Use as directed"]), random.randrange(7, 61), random.randrange(3)))
            batch(cur, "INSERT INTO prescription_items (prescription_id,medication_id,dosage_instructions,quantity_prescribed,refills_allowed) VALUES %s", rx_items)
            employees_by_branch = {branch: list(range((branch - 1) * 8 + 1, branch * 8 + 1)) for branch in range(1, 16)}
            sales_rows, item_rows = [], []
            sale_item_map = {}
            for sale_id in range(1, 50001):
                day = sample_day()
                branch = 1 + random.randrange(15)
                patient = None if random.random() < 0.18 else 1 + random.randrange(5000)
                prescription_id = None
                if patient and random.random() < 0.28:
                    eligible = [pid for pid, issued in prescription_map[patient] if issued <= day]
                    if eligible:
                        prescription_id = random.choice(eligible)
                line_count = (2, 2, 3, 2, 3)[sale_id % 5]
                seasonal_categories = CATEGORIES.copy()
                category_weights = [1.0] * len(CATEGORIES)
                category_weights[CATEGORIES.index("Respiratory")] = 3.0 if day.month in (11, 12, 1, 2) else 1.0
                category_weights[CATEGORIES.index("Allergy")] = 2.5 if day.month in (3, 4, 5) else 1.0
                category_weights[CATEGORIES.index("Vitamins")] = 1.25
                lines = []
                total = Decimal("0")
                for _ in range(line_count):
                    category = random.choices(seasonal_categories, category_weights, k=1)[0]
                    medication = random.choice(meds_by_category[category])
                    p = medication_rows[medication - 1]
                    quantity = random.choices([1, 2, 3, 4], [0.54, 0.31, 0.11, 0.04])[0]
                    unit_price = p[8]
                    discount = (unit_price * Decimal("0.05")).quantize(Decimal("0.01")) if random.random() < 0.08 else Decimal("0.00")
                    line_total = (unit_price * quantity - discount).quantize(Decimal("0.01"))
                    total += line_total
                    lines.append((sale_id, medication, quantity, unit_price, discount, line_total))
                covered = (total if random.random() < 0.35 else (total * Decimal(str(random.uniform(0.20, 0.75)))).quantize(Decimal("0.01"))) if patient and random.random() < 0.40 else Decimal("0.00")
                payment = "Insurance" if covered and covered == total else "Mixed" if covered else random.choice(["Cash", "Card"])
                sales_rows.append((branch, patient, random.choice(employees_by_branch[branch]), prescription_id, datetime.combine(day, time(random.randrange(8, 22), random.randrange(60), random.randrange(60))), payment, covered, total, "Completed"))
                sale_item_map[sale_id] = lines
                item_rows.extend(lines)
            batch(cur, "INSERT INTO sales (branch_id,patient_id,employee_id,prescription_id,sale_date,payment_method,insurance_covered_amount,total_amount,status) VALUES %s", sales_rows)
            batch(cur, "INSERT INTO sale_items (sale_id,medication_id,quantity,unit_price,discount,line_total) VALUES %s", item_rows)
            return_rows = []
            sale_status = {}
            return_reasons = ["Expired", "Damaged Packaging", "Wrong Medication", "Adverse Reaction"]
            selected_sales = random.sample(range(1, 50001), 3500)
            for sale_id in selected_sales:
                lines = sale_item_map[sale_id]
                full = random.random() < 0.08
                chosen = lines if full else [random.choice(lines)]
                sale_status[sale_id] = "Returned" if full else "Partially Returned"
                for _, medication, qty, unit_price, discount, line_total in chosen:
                    returned_qty = qty if full else random.randint(1, qty)
                    refund = (line_total * Decimal(returned_qty) / Decimal(qty)).quantize(Decimal("0.01"))
                    sale_timestamp = sales_rows[sale_id - 1][4]
                    sale_day = sale_timestamp.date()
                    return_day = sale_day + timedelta(days=random.randrange(min(180, (TODAY - sale_day).days) + 1))
                    if return_day == sale_day:
                        latest = datetime.combine(TODAY, time(23, 59))
                        return_timestamp = sale_timestamp + timedelta(minutes=random.randrange(int((latest - sale_timestamp).total_seconds() // 60) + 1))
                    else:
                        return_timestamp = datetime.combine(return_day, time(10 + random.randrange(8), random.randrange(60)))
                    return_rows.append((sale_id, medication, returned_qty, refund, random.choice(return_reasons), return_timestamp))
            batch(cur, "INSERT INTO returns (sale_id,medication_id,quantity_returned,refund_amount,reason,return_date) VALUES %s", return_rows)
            batch(cur, "UPDATE sales SET status=data.status FROM (VALUES %s) AS data(id,status) WHERE sales.id=data.id", [(sid, status) for sid, status in sale_status.items()])
            cur.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO pharmacy_readonly")
            examples = json.loads((ROOT / "assets" / "few_shot_examples.json").read_text(encoding="utf-8"))
            for example in examples:
                cur.execute("EXPLAIN " + example["query"])
                cur.fetchall()
        conn.commit()
    print(f"Seeded 12 tables and verified {len(examples)} few-shot queries: 15 branches, 120 employees, 5,000 patients, 400 medications, 20,000 prescriptions, 50,000 sales, {len(item_rows):,} sale items and {len(return_rows):,} return lines (seed={SEED}, date={TODAY}).")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Seed failed: {error}", file=sys.stderr)
        raise

CREATE TABLE IF NOT EXISTS branches (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    address TEXT,
    phone TEXT,
    opened_at DATE
);
CREATE TABLE IF NOT EXISTS employees (
    id SERIAL PRIMARY KEY,
    branch_id INTEGER REFERENCES branches(id),
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    license_number TEXT,
    password_hash TEXT NOT NULL,
    hired_at DATE
);
CREATE TABLE IF NOT EXISTS patients (
    id SERIAL PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT,
    date_of_birth DATE,
    gender TEXT,
    insurance_provider TEXT,
    created_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT
);
CREATE TABLE IF NOT EXISTS suppliers (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    contact_email TEXT,
    phone TEXT,
    country TEXT
);
CREATE TABLE IF NOT EXISTS medications (
    id SERIAL PRIMARY KEY,
    category_id INTEGER REFERENCES categories(id),
    supplier_id INTEGER REFERENCES suppliers(id),
    sku TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    generic_name TEXT,
    form TEXT,
    strength TEXT,
    requires_prescription BOOLEAN DEFAULT FALSE,
    unit_price NUMERIC(10,2) NOT NULL,
    cost_price NUMERIC(10,2) NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory (
    id SERIAL PRIMARY KEY,
    branch_id INTEGER REFERENCES branches(id),
    medication_id INTEGER REFERENCES medications(id),
    batch_number TEXT NOT NULL,
    quantity_on_hand INTEGER NOT NULL,
    reorder_level INTEGER NOT NULL,
    expiry_date DATE NOT NULL,
    updated_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS prescriptions (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER REFERENCES patients(id),
    prescribing_doctor TEXT NOT NULL,
    issued_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    status TEXT NOT NULL,
    notes TEXT
);
CREATE TABLE IF NOT EXISTS prescription_items (
    id SERIAL PRIMARY KEY,
    prescription_id INTEGER REFERENCES prescriptions(id),
    medication_id INTEGER REFERENCES medications(id),
    dosage_instructions TEXT,
    quantity_prescribed INTEGER NOT NULL,
    refills_allowed INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sales (
    id SERIAL PRIMARY KEY,
    branch_id INTEGER REFERENCES branches(id),
    patient_id INTEGER REFERENCES patients(id),
    employee_id INTEGER REFERENCES employees(id),
    prescription_id INTEGER REFERENCES prescriptions(id),
    sale_date TIMESTAMP NOT NULL,
    payment_method TEXT NOT NULL,
    insurance_covered_amount NUMERIC(10,2) DEFAULT 0,
    total_amount NUMERIC(10,2) NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sale_items (
    id SERIAL PRIMARY KEY,
    sale_id INTEGER REFERENCES sales(id),
    medication_id INTEGER REFERENCES medications(id),
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(10,2) NOT NULL,
    discount NUMERIC(10,2) DEFAULT 0,
    line_total NUMERIC(10,2) NOT NULL
);
CREATE TABLE IF NOT EXISTS returns (
    id SERIAL PRIMARY KEY,
    sale_id INTEGER REFERENCES sales(id),
    medication_id INTEGER REFERENCES medications(id),
    quantity_returned INTEGER NOT NULL,
    refund_amount NUMERIC(10,2) NOT NULL,
    reason TEXT,
    return_date TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_sales_sale_date ON sales(sale_date);
CREATE INDEX IF NOT EXISTS ix_sales_branch_date ON sales(branch_id, sale_date);
CREATE INDEX IF NOT EXISTS ix_sale_items_sale ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS ix_sale_items_medication ON sale_items(medication_id);
CREATE INDEX IF NOT EXISTS ix_inventory_expiry ON inventory(expiry_date);
CREATE INDEX IF NOT EXISTS ix_prescriptions_patient ON prescriptions(patient_id);

DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pharmacy_readonly') THEN
    GRANT CONNECT ON DATABASE pharmacy TO pharmacy_readonly;
    GRANT USAGE ON SCHEMA public TO pharmacy_readonly;
    GRANT SELECT ON ALL TABLES IN SCHEMA public TO pharmacy_readonly;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO pharmacy_readonly;
  END IF;
END $$;

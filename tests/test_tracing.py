from app.tracing import mask_rows, sanitize, scrub


def test_mask_rows_masks_sensitive_columns_and_limits_sample():
    rows = [
        {"id": 1, "patient_email": "a@example.com", "total": 10},
        {"id": 2, "patient_email": "b@example.com", "total": 20},
        {"id": 3, "patient_email": "c@example.com", "total": 30},
    ]
    masked = mask_rows(["id", "patient_email", "total"], rows, limit=2)
    assert len(masked) == 2
    assert masked[0] == {"id": 1, "patient_email": "***", "total": 10}
    assert masked[1]["patient_email"] == "***"


def test_scrub_redacts_connection_strings_and_keys():
    text = "postgresql://pharmacy_readonly:secret@postgres:5432/pharmacy gsk_abcdef123456 sk-lf-123456"
    cleaned = scrub(text)
    assert "secret" not in cleaned
    assert "gsk_abcdef123456" not in cleaned
    assert "sk-lf-123456" not in cleaned
    assert "postgresql://pharmacy_readonly:***@postgres" in cleaned


def test_sanitize_drops_secret_keys():
    payload = {"question": "q", "api_key": "gsk_123", "database_url": "postgresql://u:p@h/db", "nested": {"secret": "abc", "rows": [1, 2]}}
    cleaned = sanitize(payload)
    assert cleaned == {"question": "q", "nested": {"rows": [1, 2]}}

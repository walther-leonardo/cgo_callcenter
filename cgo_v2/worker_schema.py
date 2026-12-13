UNIT = """
CREATE TABLE job_status (
    source TEXT PRIMARY KEY, state TEXT NOT NULL,
    last_attempt_at TEXT, last_success_at TEXT, next_scheduled_at TEXT,
    error_code TEXT, retries INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE integration_alerts (
    source TEXT PRIMARY KEY, error_code TEXT NOT NULL, occurred_at TEXT NOT NULL, resolved_at TEXT
);
"""

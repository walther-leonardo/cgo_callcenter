UNIT = """
CREATE TABLE effectiveness_state (
    id INTEGER PRIMARY KEY CHECK(id=1), report_start TEXT NOT NULL, report_end TEXT NOT NULL,
    observed_at TEXT NOT NULL, input_version TEXT NOT NULL, appointments_json TEXT NOT NULL,
    presences_json TEXT NOT NULL
);
CREATE TABLE effectiveness_current (
    appointment_id TEXT PRIMARY KEY, scheduled_date TEXT NOT NULL, credited_agent_id INTEGER,
    review_required INTEGER NOT NULL, row_hash TEXT NOT NULL, payload_json TEXT NOT NULL
);
CREATE INDEX effectiveness_current_month ON effectiveness_current(scheduled_date,credited_agent_id);
CREATE TABLE matching_overrides (
    presence_id TEXT PRIMARY KEY, appointment_id TEXT NOT NULL UNIQUE, reason TEXT NOT NULL,
    actor_user_id INTEGER NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE effectiveness_changes (
    id INTEGER PRIMARY KEY, appointment_id TEXT NOT NULL, before_json TEXT, after_json TEXT,
    observed_at TEXT NOT NULL, UNIQUE(appointment_id,before_json,after_json,observed_at)
);
"""
RECONCILIATIONS = """
CREATE TABLE effectiveness_reconciliations (
    report_start TEXT NOT NULL, report_end TEXT NOT NULL, observed_at TEXT NOT NULL,
    input_version TEXT NOT NULL, PRIMARY KEY(report_start,report_end)
);
INSERT INTO effectiveness_reconciliations
    SELECT report_start,report_end,observed_at,input_version FROM effectiveness_state;
"""

UNIT="""
ALTER TABLE effectiveness_reconciliations ADD COLUMN invalidated_at TEXT;
CREATE TABLE effectiveness_contexts (
    report_start TEXT NOT NULL,report_end TEXT NOT NULL,observed_at TEXT NOT NULL,input_version TEXT NOT NULL,
    appointments_json TEXT NOT NULL,presences_json TEXT NOT NULL,valid INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY(report_start,report_end)
);
INSERT INTO effectiveness_contexts(report_start,report_end,observed_at,input_version,appointments_json,presences_json)
    SELECT report_start,report_end,observed_at,input_version,appointments_json,presences_json FROM effectiveness_state;
UPDATE effectiveness_reconciliations SET invalidated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
    WHERE NOT EXISTS(SELECT 1 FROM effectiveness_contexts c WHERE c.report_start=effectiveness_reconciliations.report_start AND c.report_end=effectiveness_reconciliations.report_end);
ALTER TABLE effectiveness_changes ADD COLUMN post_maturation INTEGER NOT NULL DEFAULT 0;
ALTER TABLE effectiveness_changes ADD COLUMN acknowledged_by INTEGER;
ALTER TABLE effectiveness_changes ADD COLUMN acknowledged_at TEXT;
"""

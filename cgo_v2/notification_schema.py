CONFIG = """
CREATE TABLE push_subscriptions (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    unit TEXT NOT NULL CHECK(unit IN ('autos','motos')), endpoint TEXT NOT NULL,
    p256dh TEXT NOT NULL, auth TEXT NOT NULL, UNIQUE(user_id,unit,endpoint)
);
CREATE TABLE notification_rules (
    user_id INTEGER NOT NULL REFERENCES users(id),unit TEXT NOT NULL CHECK(unit IN ('autos','motos')),
    event TEXT NOT NULL CHECK(event IN ('operational_summary','technical_alert')),
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), weekday_times_json TEXT NOT NULL,
    saturday_times_json TEXT NOT NULL, updated_by INTEGER NOT NULL REFERENCES users(id),
    PRIMARY KEY(user_id,unit,event)
);
"""
UNIT = """
CREATE TABLE notification_outbox (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, subscription_id INTEGER NOT NULL,
    event TEXT NOT NULL, slot TEXT NOT NULL, payload_json TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','sent','failed','skipped')),
    attempts INTEGER NOT NULL DEFAULT 0, error_code TEXT,
    UNIQUE(subscription_id,event,slot)
);
"""

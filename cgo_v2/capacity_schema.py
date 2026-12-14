CONFIG="""
CREATE TABLE workshop_capacities (
    id INTEGER PRIMARY KEY, workshop_id INTEGER NOT NULL REFERENCES workshops(id),
    effective_from TEXT NOT NULL, weekday_capacity INTEGER, saturday_capacity INTEGER,
    reason TEXT NOT NULL, actor_user_id INTEGER NOT NULL REFERENCES users(id), created_at INTEGER NOT NULL
);
CREATE INDEX workshop_capacities_latest ON workshop_capacities(workshop_id,effective_from,id);
CREATE TABLE workshop_date_caps (
    id INTEGER PRIMARY KEY, workshop_id INTEGER NOT NULL REFERENCES workshops(id),
    on_date TEXT NOT NULL, capacity INTEGER, reason TEXT NOT NULL,
    actor_user_id INTEGER NOT NULL REFERENCES users(id), created_at INTEGER NOT NULL
);
CREATE INDEX workshop_date_caps_latest ON workshop_date_caps(workshop_id,on_date,id);
ALTER TABLE target_reductions ADD COLUMN capacity_basis_json TEXT;
"""

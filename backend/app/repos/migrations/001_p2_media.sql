-- P2 event ratings. This file is re-executed on every startup, so it only
-- contains idempotent statements (new tables). New columns on existing tables
-- are added by ensure_column() in app/repos/database.py, which also upgrades
-- databases created by an older schema.
CREATE TABLE IF NOT EXISTS event_ratings (
  id INTEGER PRIMARY KEY,
  event_id INTEGER NOT NULL REFERENCES events(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE (event_id, user_id)
);

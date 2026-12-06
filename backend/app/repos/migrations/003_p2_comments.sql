-- P2 event discussion. This file is re-executed on every startup, so it only
-- contains idempotent statements (new tables). New columns on existing tables
-- are added by ensure_column() in app/repos/database.py.
CREATE TABLE IF NOT EXISTS event_comments (
  id INTEGER PRIMARY KEY,
  event_id INTEGER NOT NULL REFERENCES events(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  content TEXT NOT NULL,
  created_at TEXT NOT NULL
);

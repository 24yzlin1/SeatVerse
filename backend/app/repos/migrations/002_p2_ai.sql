-- P2 AI call audit / daily quota table. Re-executed on every startup, so it
-- only contains idempotent statements (new tables and indexes).
--
-- One row per accepted AI call (seat recommendation or chat). `kind` mirrors
-- docs/contracts/api.md §4.6; `ok` records whether the call was served
-- successfully. The quota is shared by both AI endpoints, so counting does not
-- filter by `kind`.
CREATE TABLE IF NOT EXISTS ai_interactions (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  kind TEXT NOT NULL CHECK (kind IN ('seat_recommendation', 'chat')),
  event_id INTEGER,
  created_at TEXT NOT NULL,
  ok INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_ai_interactions_user_time
  ON ai_interactions (user_id, created_at);

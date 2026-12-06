-- P2 event lottery (task B5). Idempotent: only CREATE ... IF NOT EXISTS.
-- A user may hold several bookings after A1 (one seat = one booking); the
-- lottery draws by user_id, so the winner list stores the representative
-- booking (lowest booking id) only for showing a seat label.
CREATE TABLE IF NOT EXISTS event_lotteries (
  id INTEGER PRIMARY KEY,
  event_id INTEGER NOT NULL UNIQUE REFERENCES events(id),
  title TEXT NOT NULL,
  prize TEXT NOT NULL,
  winners_count INTEGER NOT NULL CHECK (winners_count BETWEEN 1 AND 50),
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','drawn')),
  created_at TEXT NOT NULL,
  drawn_at TEXT
);

CREATE TABLE IF NOT EXISTS lottery_winners (
  id INTEGER PRIMARY KEY,
  lottery_id INTEGER NOT NULL REFERENCES event_lotteries(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  booking_id INTEGER NOT NULL REFERENCES bookings(id),
  drawn_at TEXT NOT NULL,
  UNIQUE (lottery_id, user_id)
);

CREATE INDEX IF NOT EXISTS ix_lottery_winners_lottery
  ON lottery_winners (lottery_id, id);

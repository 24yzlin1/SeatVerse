"""SQL directory for database migrations (000_schema.sql, 001_p2_media.sql, ...).

Migrations are executed by `app.repos.database.run_migrations()`, which reads
every `.sql` file in this directory **in filename order** and applies each file
**once**, recording it in the `schema_migrations` table (see `database.py`);
already-recorded files are skipped. No Python logic lives here directly, to
avoid overlapping responsibilities with the repos layer.

Conventions (P2 C1 / E-01):
- new tables and indexes use `CREATE ... IF NOT EXISTS` so a file can be
  re-applied safely;
- new columns on existing tables are added by `ensure_column()` in
  `database.py`, never by a non-idempotent `ALTER TABLE` in these files;
- the numeric prefix is a single increasing step (one file per number) that
  fixes the apply order.
"""

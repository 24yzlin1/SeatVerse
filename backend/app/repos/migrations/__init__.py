"""SQL directory for database migrations (000_schema.sql, 001_p2_media.sql).

Migrations are executed by `app.repos.database.run_migrations()`, which runs every
`.sql` file in this directory in filename order; no Python logic lives here directly,
to avoid overlapping responsibilities with the repos layer.
"""

from sqlalchemy import inspect, text

from app.db import engine

COLUMN_MIGRATIONS = {
    "scrape_logs": [
        ("source", "VARCHAR(20) NOT NULL DEFAULT 'api'"),
        ("ip_address", "VARCHAR(64) NULL"),
        ("result_title", "VARCHAR(500) NULL"),
        ("result_content", "TEXT NULL"),
        ("result_published_at", "VARCHAR(64) NULL"),
        ("result_updated_at", "VARCHAR(64) NULL"),
    ],
    "site_settings": [
        ("scrape_rate_limit_per_minute", "INT NOT NULL DEFAULT 30"),
        ("playground_rate_limit_per_minute", "INT NOT NULL DEFAULT 10"),
    ],
}

COLUMN_TYPE_MIGRATIONS = {
    "scrape_logs": [
        ("result_title", "TEXT NULL"),
        ("result_content", "LONGTEXT NULL"),
    ],
}


def migrate_existing_columns():
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        for table, columns in COLUMN_MIGRATIONS.items():
            if table not in existing_tables:
                continue
            existing_columns = {c["name"] for c in inspector.get_columns(table)}
            for column_name, ddl in columns:
                if column_name in existing_columns:
                    continue
                conn.execute(text(f"ALTER TABLE `{table}` ADD COLUMN `{column_name}` {ddl}"))
                print(f"Kolom baru ditambahkan: {table}.{column_name}")

        for table, columns in COLUMN_TYPE_MIGRATIONS.items():
            if table not in existing_tables:
                continue
            existing_columns = {c["name"] for c in inspector.get_columns(table)}
            for column_name, ddl in columns:
                if column_name not in existing_columns:
                    continue
                conn.execute(text(f"ALTER TABLE `{table}` MODIFY COLUMN `{column_name}` {ddl}"))

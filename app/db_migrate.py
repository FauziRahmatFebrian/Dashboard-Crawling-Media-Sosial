from sqlalchemy import inspect, text

from app.db import engine

MYSQL_COLUMN_MIGRATIONS = {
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
    "admin_users": [
        ("role", "VARCHAR(20) NOT NULL DEFAULT 'superadmin'"),
    ],
    "search_logs": [
        ("language", "VARCHAR(10) NULL"),
        ("duration_seconds", "FLOAT NOT NULL DEFAULT 0"),
        ("provider", "VARCHAR(20) NOT NULL DEFAULT 'serper'"),
        ("google_token_id", "INT NULL"),
    ],
    "social_media_cookies": [
        ("tipe", "VARCHAR(50) NOT NULL"),
        ("file_path", "VARCHAR(255) NOT NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "LONGTEXT NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "proxies": [
        ("provider", "VARCHAR(255) NOT NULL"),
        ("proxy", "VARCHAR(255) NOT NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "LONGTEXT NULL"),
        ("created_at", "DATETIME NULL"),
    ],
}

MYSQL_COLUMN_TYPE_MIGRATIONS = {
    "scrape_logs": [
        ("result_title", "TEXT NULL"),
        ("result_content", "LONGTEXT NULL"),
    ],
}

POSTGRES_COLUMN_MIGRATIONS = {
    "scrape_logs": [
        ("source", "VARCHAR(20) NOT NULL DEFAULT 'api'"),
        ("ip_address", "VARCHAR(64)"),
        ("result_title", "VARCHAR(500)"),
        ("result_content", "TEXT"),
        ("result_published_at", "VARCHAR(64)"),
        ("result_updated_at", "VARCHAR(64)"),
    ],
    "site_settings": [
        ("scrape_rate_limit_per_minute", "INTEGER NOT NULL DEFAULT 30"),
        ("playground_rate_limit_per_minute", "INTEGER NOT NULL DEFAULT 10"),
    ],
    "admin_users": [
        ("role", "VARCHAR(20) NOT NULL DEFAULT 'superadmin'"),
    ],
    "search_logs": [
        ("language", "VARCHAR(10)"),
        ("duration_seconds", "DOUBLE PRECISION NOT NULL DEFAULT 0"),
        ("provider", "VARCHAR(20) NOT NULL DEFAULT 'serper'"),
        ("google_token_id", "INTEGER"),
    ],
    "social_media_cookies": [
        ("tipe", "VARCHAR(50) NOT NULL"),
        ("file_path", "VARCHAR(255) NOT NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "TEXT"),
        ("created_at", "TIMESTAMP"),
    ],
    "proxies": [
        ("provider", "VARCHAR(255) NOT NULL"),
        ("proxy", "VARCHAR(255) NOT NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "TEXT"),
        ("created_at", "TIMESTAMP"),
    ],
}

POSTGRES_COLUMN_TYPE_MIGRATIONS = {
    "scrape_logs": [
        ("result_title", "TEXT"),
        ("result_content", "TEXT"),
    ],
}


def _get_table_names(sync_conn):
    return inspect(sync_conn).get_table_names()


def _get_column_names(sync_conn, table):
    return {c["name"] for c in inspect(sync_conn).get_columns(table)}


async def migrate_existing_columns():
    is_postgres = engine.dialect.name == "postgresql"
    column_migrations = POSTGRES_COLUMN_MIGRATIONS if is_postgres else MYSQL_COLUMN_MIGRATIONS
    column_type_migrations = POSTGRES_COLUMN_TYPE_MIGRATIONS if is_postgres else MYSQL_COLUMN_TYPE_MIGRATIONS
    q = '"' if is_postgres else "`"

    async with engine.begin() as conn:
        existing_tables = set(await conn.run_sync(_get_table_names))

        for table, columns in column_migrations.items():
            if table not in existing_tables:
                continue
            existing_columns = await conn.run_sync(_get_column_names, table)
            for column_name, ddl in columns:
                if column_name in existing_columns:
                    continue
                await conn.execute(text(f"ALTER TABLE {q}{table}{q} ADD COLUMN {q}{column_name}{q} {ddl}"))
                print(f"Kolom baru ditambahkan: {table}.{column_name}")

        for table, columns in column_type_migrations.items():
            if table not in existing_tables:
                continue
            existing_columns = await conn.run_sync(_get_column_names, table)
            for column_name, ddl in columns:
                if column_name not in existing_columns:
                    continue
                if is_postgres:
                    await conn.execute(text(f"ALTER TABLE {q}{table}{q} ALTER COLUMN {q}{column_name}{q} TYPE {ddl}"))
                else:
                    await conn.execute(text(f"ALTER TABLE {q}{table}{q} MODIFY COLUMN {q}{column_name}{q} {ddl}"))

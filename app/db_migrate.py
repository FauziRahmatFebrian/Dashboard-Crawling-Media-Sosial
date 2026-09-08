from sqlalchemy import inspect, text

from app.db import engine

# ==========================================
# MYSQL MIGRATIONS
# ==========================================
MYSQL_COLUMN_MIGRATIONS = {
    "api_keys": [
        ("label", "VARCHAR(255) NULL"),
        ("key_hash", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("prefix", "VARCHAR(16) NOT NULL DEFAULT ''"),
        ("context", "VARCHAR(255) NULL"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        ("created_at", "DATETIME NULL"),
        ("revoked_at", "DATETIME NULL"),
        ("last_used_at", "DATETIME NULL"),
    ],
    "admin_users": [
        ("email", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("name", "VARCHAR(255) NULL"),
        ("password_hash", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("role", "VARCHAR(20) NOT NULL DEFAULT 'superadmin'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        ("created_at", "DATETIME NULL"),
        ("last_login_at", "DATETIME NULL"),
    ],
    "site_settings": [
        ("site_name", "VARCHAR(255) NOT NULL DEFAULT 'Crawl Odeva'"),
        ("logo_path", "VARCHAR(500) NULL"),
        ("favicon_path", "VARCHAR(500) NULL"),
        ("scrape_rate_limit_per_minute", "INT NOT NULL DEFAULT 30"),
        ("playground_rate_limit_per_minute", "INT NOT NULL DEFAULT 10"),
        ("default_search_provider", "VARCHAR(20) NOT NULL DEFAULT 'serper'"),
        ("updated_at", "DATETIME NULL"),
    ],
    "blocked_ips": [
        ("ip_address", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("reason", "VARCHAR(255) NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "serper_tokens": [
        ("token", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("label", "VARCHAR(255) NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        ("last_response", "TEXT NULL"),
        ("last_used_at", "DATETIME NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "google_search_tokens": [
        ("api_key", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("cx", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("label", "VARCHAR(255) NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        ("last_response", "TEXT NULL"),
        ("last_used_at", "DATETIME NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "scrape_logs": [
        ("url", "VARCHAR(2048) NOT NULL DEFAULT ''"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT ''"),
        ("duration_seconds", "FLOAT NOT NULL DEFAULT 0"),
        ("extraction_method", "VARCHAR(50) NULL"),
        ("error_message", "TEXT NULL"),
        ("api_key_id", "INT NULL"),
        ("source", "VARCHAR(20) NOT NULL DEFAULT 'api'"),
        ("ip_address", "VARCHAR(64) NULL"),
        ("result_title", "TEXT NULL"),
        ("result_content", "LONGTEXT NULL"),
        ("result_published_at", "VARCHAR(64) NULL"),
        ("result_updated_at", "VARCHAR(64) NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "search_contexts": [
        ("name", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("description", "TEXT NULL"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        ("created_at", "DATETIME NULL"),
    ],
    "search_logs": [
        ("query", "VARCHAR(1000) NOT NULL DEFAULT ''"),
        ("context", "VARCHAR(255) NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT ''"),
        ("duration_seconds", "FLOAT NOT NULL DEFAULT 0"),
        ("provider", "VARCHAR(20) NOT NULL DEFAULT 'serper'"),
        ("country", "VARCHAR(10) NULL"),
        ("language", "VARCHAR(10) NULL"),
        ("num", "INT NULL"),
        ("page", "INT NULL"),
        ("result", "LONGTEXT NULL"),
        ("error_message", "TEXT NULL"),
        ("api_key_id", "INT NULL"),
        ("search_token_id", "INT NULL"),
        ("google_token_id", "INT NULL"),
        ("source", "VARCHAR(20) NOT NULL DEFAULT 'api'"),
        ("ip_address", "VARCHAR(64) NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "social_media_cookies": [
        ("tipe", "VARCHAR(50) NOT NULL DEFAULT ''"),
        ("file_path", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "LONGTEXT NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "proxies": [
        ("provider", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("proxy", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "LONGTEXT NULL"),
        ("created_at", "DATETIME NULL"),
    ],
    "scrape_social_media_logs": [
        ("platform", "VARCHAR(50) NOT NULL DEFAULT 'facebook'"),
        ("tipe", "VARCHAR(50) NOT NULL DEFAULT 'profile'"),
        ("username", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("limit_count", "INT NULL"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'success'"),
        ("duration_seconds", "FLOAT NOT NULL DEFAULT 0"),
        ("extraction_method", "VARCHAR(50) NULL"),
        ("error_message", "TEXT NULL"),
        ("api_key_id", "INT NULL"),
        ("source", "VARCHAR(50) NOT NULL DEFAULT 'api/playground'"),
        ("ip_address", "VARCHAR(64) NULL"),
        ("result_json", "LONGTEXT NULL"),
        ("created_at", "DATETIME NULL"),
    ],
}

MYSQL_COLUMN_TYPE_MIGRATIONS = {
    "scrape_logs": [
        ("result_title", "TEXT NULL"),
        ("result_content", "LONGTEXT NULL"),
    ],
}

# ==========================================
# POSTGRESQL MIGRATIONS
# ==========================================
POSTGRES_COLUMN_MIGRATIONS = {
    "api_keys": [
        ("label", "VARCHAR(255)"),
        ("key_hash", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("prefix", "VARCHAR(16) NOT NULL DEFAULT ''"),
        ("context", "VARCHAR(255)"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("created_at", "TIMESTAMP"),
        ("revoked_at", "TIMESTAMP"),
        ("last_used_at", "TIMESTAMP"),
    ],
    "admin_users": [
        ("email", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("name", "VARCHAR(255)"),
        ("password_hash", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("role", "VARCHAR(20) NOT NULL DEFAULT 'superadmin'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("created_at", "TIMESTAMP"),
        ("last_login_at", "TIMESTAMP"),
    ],
    "site_settings": [
        ("site_name", "VARCHAR(255) NOT NULL DEFAULT 'Crawl Odeva'"),
        ("logo_path", "VARCHAR(500)"),
        ("favicon_path", "VARCHAR(500)"),
        ("scrape_rate_limit_per_minute", "INTEGER NOT NULL DEFAULT 30"),
        ("playground_rate_limit_per_minute", "INTEGER NOT NULL DEFAULT 10"),
        ("default_search_provider", "VARCHAR(20) NOT NULL DEFAULT 'serper'"),
        ("updated_at", "TIMESTAMP"),
    ],
    "blocked_ips": [
        ("ip_address", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("reason", "VARCHAR(255)"),
        ("created_at", "TIMESTAMP"),
    ],
    "serper_tokens": [
        ("token", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("label", "VARCHAR(255)"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("last_response", "TEXT"),
        ("last_used_at", "TIMESTAMP"),
        ("created_at", "TIMESTAMP"),
    ],
    "google_search_tokens": [
        ("api_key", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("cx", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("label", "VARCHAR(255)"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("last_response", "TEXT"),
        ("last_used_at", "TIMESTAMP"),
        ("created_at", "TIMESTAMP"),
    ],
    "scrape_logs": [
        ("url", "VARCHAR(2048) NOT NULL DEFAULT ''"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT ''"),
        ("duration_seconds", "DOUBLE PRECISION NOT NULL DEFAULT 0"),
        ("extraction_method", "VARCHAR(50)"),
        ("error_message", "TEXT"),
        ("api_key_id", "INTEGER"),
        ("source", "VARCHAR(20) NOT NULL DEFAULT 'api'"),
        ("ip_address", "VARCHAR(64)"),
        ("result_title", "TEXT"),
        ("result_content", "TEXT"),
        ("result_published_at", "VARCHAR(64)"),
        ("result_updated_at", "VARCHAR(64)"),
        ("created_at", "TIMESTAMP"),
    ],
    "search_contexts": [
        ("name", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("description", "TEXT"),
        ("is_active", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("created_at", "TIMESTAMP"),
    ],
    "search_logs": [
        ("query", "VARCHAR(1000) NOT NULL DEFAULT ''"),
        ("context", "VARCHAR(255)"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT ''"),
        ("duration_seconds", "DOUBLE PRECISION NOT NULL DEFAULT 0"),
        ("provider", "VARCHAR(20) NOT NULL DEFAULT 'serper'"),
        ("country", "VARCHAR(10)"),
        ("language", "VARCHAR(10)"),
        ("num", "INTEGER"),
        ("page", "INTEGER"),
        ("result", "TEXT"),
        ("error_message", "TEXT"),
        ("api_key_id", "INTEGER"),
        ("search_token_id", "INTEGER"),
        ("google_token_id", "INTEGER"),
        ("source", "VARCHAR(20) NOT NULL DEFAULT 'api'"),
        ("ip_address", "VARCHAR(64)"),
        ("created_at", "TIMESTAMP"),
    ],
    "social_media_cookies": [
        ("tipe", "VARCHAR(50) NOT NULL DEFAULT ''"),
        ("file_path", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "TEXT"),
        ("created_at", "TIMESTAMP"),
    ],
    "proxies": [
        ("provider", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("proxy", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'active'"),
        ("last_response", "TEXT"),
        ("created_at", "TIMESTAMP"),
    ],
    "scrape_social_media_logs": [
        ("platform", "VARCHAR(50) NOT NULL DEFAULT 'facebook'"),
        ("tipe", "VARCHAR(50) NOT NULL DEFAULT 'profile'"),
        ("username", "VARCHAR(255) NOT NULL DEFAULT ''"),
        ("limit_count", "INTEGER"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'success'"),
        ("duration_seconds", "DOUBLE PRECISION NOT NULL DEFAULT 0"),
        ("extraction_method", "VARCHAR(50)"),
        ("error_message", "TEXT"),
        ("api_key_id", "INTEGER"),
        ("source", "VARCHAR(50) NOT NULL DEFAULT 'api/playground'"),
        ("ip_address", "VARCHAR(64)"),
        ("result_json", "TEXT"),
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

if __name__ == "__main__":
    import asyncio
    asyncio.run(migrate_existing_columns())
    print("Migrasi struktur database selesai!")
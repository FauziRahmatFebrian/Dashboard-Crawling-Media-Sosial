import asyncio
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import models  # noqa: F401  ensures models are registered on Base
from app.config import settings
from app.db import AsyncSessionLocal, Base, engine
from app.db_migrate import migrate_existing_columns
from app.services import admin_users as admin_users_service


def _create_database_postgres(parsed, db_name: str):
    import psycopg2

    conn = psycopg2.connect(
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 5432,
        user=parsed.username or "postgres",
        password=parsed.password or "",
        dbname="postgres",
    )
    conn.autocommit = True  # CREATE DATABASE can't run inside a transaction
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
            if not cur.fetchone():
                cur.execute(f'CREATE DATABASE "{db_name}"')
    finally:
        conn.close()


def _create_database_mysql(parsed, db_name: str):
    import pymysql

    conn = pymysql.connect(
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 3306,
        user=parsed.username or "root",
        password=parsed.password or "",
    )
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4")
        conn.commit()
    finally:
        conn.close()


def create_database_if_missing():
    url = settings.database_url.replace("+asyncpg", "").replace("+aiomysql", "")
    parsed = urlparse(url)
    db_name = parsed.path.lstrip("/")

    if settings.db_connection == "postgresql":
        _create_database_postgres(parsed, db_name)
    else:
        _create_database_mysql(parsed, db_name)


async def seed_superadmin():
    async with AsyncSessionLocal() as db:
        if await admin_users_service.get_user_by_email(db, settings.superadmin_email):
            return
        raw_password = secrets.token_urlsafe(12)
        await admin_users_service.create_user(db, settings.superadmin_email, "Super Admin", raw_password)
        print("=" * 60)
        print("Superadmin dibuat:")
        print(f"  Email    : {settings.superadmin_email}")
        print(f"  Password : {raw_password}")
        print("Simpan password ini sekarang — tidak akan ditampilkan lagi.")
        print("Bisa diganti lewat halaman Users setelah login.")
        print("=" * 60)


async def async_main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await migrate_existing_columns()
    await seed_superadmin()


def main():
    create_database_if_missing()
    asyncio.run(async_main())
    print("Database & tabel siap.")


if __name__ == "__main__":
    main()

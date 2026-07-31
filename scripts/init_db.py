import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse, unquote

import pymysql

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import models  # noqa: F401  ensures models are registered on Base
from app.config import settings
from app.db import Base, SessionLocal, engine
from app.db_migrate import migrate_existing_columns
from app.services import admin_users as admin_users_service


def create_database_if_missing():
    parsed = urlparse(settings.database_url.replace("mysql+pymysql", "mysql"))
    db_name = parsed.path.lstrip("/")

    conn = pymysql.connect(
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 3306,
        user=unquote(parsed.username) if parsed.username else "root",
        password=unquote(parsed.password) if parsed.password else "",
    )
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4")
        conn.commit()
    finally:
        conn.close()


def seed_superadmin():
    db = SessionLocal()
    try:
        if admin_users_service.get_user_by_email(db, settings.superadmin_email):
            return
        raw_password = secrets.token_urlsafe(12)
        admin_users_service.create_user(db, settings.superadmin_email, "Super Admin", raw_password)
        print("=" * 60)
        print("Superadmin dibuat:")
        print(f"  Email    : {settings.superadmin_email}")
        print(f"  Password : {raw_password}")
        print("Simpan password ini sekarang — tidak akan ditampilkan lagi.")
        print("Bisa diganti lewat halaman Users setelah login.")
        print("=" * 60)
    finally:
        db.close()


def main():
    create_database_if_missing()
    Base.metadata.create_all(bind=engine)
    migrate_existing_columns()
    seed_superadmin()
    print("Database & tabel siap.")


if __name__ == "__main__":
    main()
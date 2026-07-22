"""Bantu menyimpan session login untuk platform media sosial.

Membuka jendela browser asli agar pengguna login SENDIRI secara manual
(kredensial tidak pernah diketik atau dilihat oleh skrip ini). Setelah
login berhasil, cookie/session disimpan sebagai storage_state Playwright
di cookies/<platform>.json, lalu dipakai otomatis oleh /scrape saat
mengakses domain platform tersebut.

Pemakaian:
    python scripts/save_login_session.py facebook
    python scripts/save_login_session.py instagram
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright  # noqa: E402

from app.config import settings  # noqa: E402

PLATFORM_URLS = {
    "facebook": "https://www.facebook.com/login",
    "instagram": "https://www.instagram.com/accounts/login/",
    "twitter": "https://twitter.com/login",
    "tiktok": "https://www.tiktok.com/login",
    "linkedin": "https://www.linkedin.com/login",
    "threads": "https://www.threads.net/login",
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in PLATFORM_URLS:
        options = ", ".join(PLATFORM_URLS.keys())
        print(f"Pemakaian: python scripts/save_login_session.py <{options}>")
        sys.exit(1)

    platform = sys.argv[1]
    cookies_dir = settings.cookies_dir
    os.makedirs(cookies_dir, exist_ok=True)
    output_path = os.path.join(cookies_dir, f"{platform}.json")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(PLATFORM_URLS[platform])

        print("Jendela browser sudah terbuka.")
        print("Silakan login secara manual di jendela tersebut.")
        print("Setelah berhasil login dan halaman utama tampil, kembali ke terminal ini lalu tekan Enter.")
        input()

        context.storage_state(path=output_path)
        browser.close()
        print(f"Session tersimpan di {output_path}")


if __name__ == "__main__":
    main()

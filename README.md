# Extract Content

## Fitur

1. Ekstraksi otomatis: `title`, `content` (teks bersih), `published_at`, `updated_at`.
   - Artikel/berita: `trafilatura` atas HTML statis, dengan fallback bertingkat — kalau konten kosong/tipis (situs JS-heavy), otomatis render pakai Playwright lalu coba ekstrak ulang, dan sebagai upaya terakhir membaca teks lintas shadow DOM (untuk situs berbasis web component seperti MSN).
   - Media sosial: `Playwright` (render JS) + fallback meta tag Open Graph.
2. REST API (`/scrape`) dikonfigurasi via `.env`, hanya butuh parameter `url` + header `Authorization: Bearer <api key>`.
3. Panel admin (login, sidebar + topbar, tema terang) untuk:
   - **Dashboard** — kartu Total Sx`can/Sukses/Gagal + grafik total hit per hari (filter rentang tanggal).
   - **Playground** — uji `POST /scrape` langsung pakai API key sungguhan, sama seperti pemanggilan dari luar.
   - **API Keys** — generate & revoke, dipakai untuk auth `/scrape` (juga bisa lewat Postman).
   - **Users** — kelola akun yang boleh login ke panel admin.
   - **Scan Logs** — riwayat tiap pemanggilan `/scrape`: durasi, status, IP pemanggil, judul/konten/tanggal hasil ekstraksi, dan pesan error kalau gagal.
   - **Blocked IPs** — blokir IP yang mencurigakan supaya tidak bisa panggil `/scrape` sama sekali.
   - **Settings** — nama website, logo, favicon, dan rate limit `/scrape`.
   - Tabel di semua halaman pakai server-side pagination/search/sort (protokol DataTables.net) supaya tetap ringan walau datanya banyak.

## Batasan penting: Facebook & Instagram

Facebook dan Instagram menyembunyikan sebagian besar konten di balik login wall untuk pengunjung anonim. Tanpa session login, hasil ekstraksi dari kedua platform ini kemungkinan hanya berupa data publik terbatas (og:title/og:description) dan akan menyertakan field `warning` di respons.

Untuk hasil lebih lengkap, simpan session login **milik kamu sendiri** (skrip ini tidak pernah menangani password kamu — kamu login manual di jendela browser yang terbuka):

```bash
venv\Scripts\python scripts\save_login_session.py facebook
venv\Scripts\python scripts\save_login_session.py instagram
```

Ikuti instruksi di terminal: login manual di jendela browser yang terbuka, lalu tekan Enter di terminal. Session akan tersimpan di `cookies/facebook.json` / `cookies/instagram.json` dan otomatis dipakai saat scrape ke domain tersebut.

## Situs berat JavaScript / web component (mis. MSN)

Untuk situs artikel yang kontennya di-render lewat JavaScript, `extract_generic` otomatis eskalasi ke render Playwright. Sebagian situs (mis. MSN) menaruh isi artikel di dalam shadow DOM lewat custom element — untuk kasus ini ada fallback tambahan yang membaca teks lintas shadow root. Hasilnya **valid tapi bisa memuat teks tambahan** (menu/navigasi/artikel terkait) karena tidak melalui boilerplate-removal seperti trafilatura; kondisi ini selalu ditandai lewat field `warning` di response dan `extraction_method: "playwright-shadow-dom"`.

## Setup

1. Buat & aktifkan virtual environment, lalu install dependency:

   ```bash
   python -m venv venv
   venv\Scripts\pip install -r requirements.txt
   venv\Scripts\python -m playwright install chromium
   venv\Scripts\python -m playwright install chromium-headless-shell
   ```

2. Salin `.env.example` ke `.env` dan sesuaikan (`GENERATE_KEY_SECRET`, `SESSION_SECRET`, `SUPERADMIN_EMAIL`, dan `DB_HOST`/`DB_PORT`/`DB_DATABASE`/`DB_USERNAME`/`DB_PASSWORD` kalau kredensial MySQL berbeda dari `root` tanpa password).

3. Buat database, tabel MySQL, dan akun superadmin default:

   ```bash
   venv\Scripts\python scripts\init_db.py
   ```

   Password superadmin acak akan ditampilkan **satu kali** di terminal — simpan, atau ganti nanti lewat halaman Users.

4. Jalankan server:

   ```bash
   venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8088 --reload
   ```

   Port default `8088` (diatur lewat `APP_PORT` di `.env`) — sengaja bukan `8000` supaya tidak bentrok dengan project lain yang sering pakai port itu (mis. `php -S 127.0.0.1:8000`).

5. Buka panel admin di [http://127.0.0.1:8088/admin/login](http://127.0.0.1:8088/admin/login). Mengunjungi `/` langsung redirect ke halaman login — tidak ada halaman publik.

## Deploy ke Production (Nginx + Gunicorn)

Panduan lengkap ada di [`deploy/DEPLOY.md`](deploy/DEPLOY.md) — mencakup systemd service, konfigurasi Nginx (reverse proxy + static file + HTTPS via Certbot), dan cara update. Gunicorn butuh Linux (tidak jalan di Windows), jadi ini untuk server production, bukan komputer dev Windows kamu.

## Panel Admin

Login di `/admin/login` dengan akun dari `admin_users` (default: `SUPERADMIN_EMAIL` di `.env`, password hasil `init_db.py`).

- `/admin/dashboard` — halaman awal setelah login: kartu Total Scan/Sukses/Gagal, grafik total hit per hari (filter rentang tanggal).
- `/admin/playground` — uji `POST /scrape` langsung: isi API Key + URL, hasilnya sama persis seperti panggilan dari Postman/aplikasi lain (ikut rate limit & IP block yang sama, tercatat normal di Scan Logs).
- `/admin/keys` — generate/revoke/hapus API key, dengan modal "tampilkan sekali" untuk key mentah.
- `/admin/users` — tambah user, aktif/nonaktifkan, reset password, hapus (tidak bisa menghapus/menonaktifkan admin aktif terakhir).
- `/admin/logs` — riwayat scrape (URL, status, durasi, sumber, IP pemanggil, API key); klik **Detail** untuk lihat judul/konten/tanggal terbit-update hasil ekstraksi, pesan error penuh, dan tombol **Blokir IP Ini**.
- `/admin/blocked-ips` — kelola daftar IP yang diblokir dari `/scrape` (403 walau API key valid).
- `/admin/settings` — nama website, logo & favicon (PNG/JPG/SVG/WEBP/ICO, maks 2MB), serta rate limit `/scrape`.
- `/admin/docs` — API Docs (Swagger UI), hanya berisi dokumentasi `POST /scrape` dan `POST /api/generate/keys/{id}/revoke`. Hanya bisa diakses setelah login, tidak publik.

### Rate limiting & IP blocking

- Setiap API key punya batas request/menit sendiri untuk `/scrape` (default 30/menit) — diatur di Settings. Playground ikut limit yang sama karena memanggil `/scrape` langsung. Kalau lebih, request ditolak `429` dan tetap tercatat di log dengan status `rate_limited`.
- IP yang diblokir lewat `/admin/blocked-ips` (atau tombol "Blokir IP Ini" di detail log) langsung ditolak `403` untuk `/scrape`, walau API key-nya masih valid — tercatat di log dengan status `blocked`.
- Rate limiter jalan in-memory per proses; kalau nanti di-deploy dengan banyak worker/proses, perlu diganti ke store bersama (mis. Redis) supaya limitnya konsisten lintas proses.

## Manajemen API Key via Postman

Selain lewat panel admin, API key juga bisa dikelola lewat endpoint JSON — cocok untuk Postman. Semua endpoint ini butuh header `Authorization: Bearer <generate key secret>`, nilainya sama dengan `GENERATE_KEY_SECRET` di `.env` (bukan API key hasil generate — ini secret terpisah khusus untuk mengelola key).

| Aksi | Method & Path | Body |
|---|---|---|
| Generate key baru | `POST /api/generate/keys` | `{"label": "postman-test"}` |
| List semua key | `GET /api/generate/keys` | - |
| Revoke key | `POST /api/generate/keys/revoke` | `{"api_key": "sk_..."}` |
| Hapus permanen | `DELETE /api/generate/keys` | `{"api_key": "sk_..."}` |

Response `POST /api/generate/keys` menampilkan `api_key` mentah **hanya sekali** — simpan baik-baik, karena setelahnya hanya hash yang tersimpan di database. Revoke dan hapus dilakukan pakai nilai `api_key` itu sendiri, bukan ID internal.

> Catatan: endpoint ini sebelumnya ada di `/admin/keys`, lalu dipindah ke `/api/admin/keys`, sekarang jadi `/api/generate/keys` supaya tidak bentrok dengan halaman panel admin (`/admin/keys`) yang pakai login session.

## Endpoint Scrape

`POST /scrape` butuh header `Authorization: Bearer <api key hasil generate>`.

```bash
curl -X POST http://127.0.0.1:8088/scrape \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk_xxx" \
  -d "{\"url\": \"https://contoh.com/artikel\"}"
```

Contoh response:

```json
{
  "url": "https://contoh.com/artikel",
  "title": "Judul Artikel",
  "content": "Isi artikel yang sudah bersih dari navbar/footer...",
  "site_name": "contoh.com",
  "published_at": "2026-07-18T09:00:00",
  "updated_at": null,
  "extraction_method": "trafilatura",
  "warning": null
}
```

Setiap pemanggilan (sukses maupun gagal) otomatis dicatat ke tabel `scrape_logs` dan bisa dilihat di `/admin/logs`.

## Struktur Project

```
app/
  main.py              FastAPI app, routing (/ redirect ke login), SessionMiddleware
  config.py            Konfigurasi dari .env
  db.py                Koneksi SQLAlchemy ke MySQL
  db_migrate.py        Migrasi ringan: ALTER TABLE kolom baru saat startup
  models.py            ApiKey, AdminUser, ScrapeLog, SiteSetting, BlockedIp
  schemas.py           Pydantic request/response schema
  auth.py              Auth Authorization: Bearer (consume) & generate-secret (Postman)
  session_auth.py       Auth session cookie (panel admin)
  security.py           Hash & verify password (bcrypt)
  browser_manager.py    Singleton browser Playwright
  extractor/
    generic.py         Ekstraksi artikel: trafilatura -> render Playwright -> shadow DOM fallback
    social.py           Ekstraksi media sosial (Playwright)
    base.py              Router internal: pilih strategi sesuai domain
  services/
    api_keys.py          Logic create/list/revoke/delete API key
    admin_users.py        Logic create/toggle/reset/delete user (dengan row-lock anti race condition)
    settings.py            Get/update pengaturan situs
    uploads.py               Simpan file logo/favicon
    datatable.py              Parser & formatter protokol DataTables
    rate_limiter.py            Sliding-window rate limit in-memory
    blocked_ips.py              Logic block/unblock IP
    client_ip.py                 Ambil IP asli dari request (X-Forwarded-For fallback)
  routers/
    scrape.py             Endpoint POST /scrape (+rate limit, IP block, logging lengkap)
    keys.py                Endpoint /api/generate/keys (Postman)
    admin_panel.py           Halaman panel admin (login, dashboard, playground, keys, users, logs, blocked-ips, settings)
    admin_data.py             Endpoint JSON untuk DataTable, dashboard stats, & aksi panel admin
  templates/admin/
    layout.html, login.html, dashboard.html, playground.html, keys.html, users.html, logs.html, blocked_ips.html, settings.html
  static/
    admin.css                   Tema terang panel admin
    admin/                       common.js, dashboard.js, playground.js, keys.js, users.js, logs.js, blocked_ips.js, settings.js
    uploads/                      Logo & favicon hasil upload
scripts/
  init_db.py               Buat database, tabel MySQL, migrasi kolom, seed superadmin
  save_login_session.py     Simpan session login manual untuk FB/IG/dll
```

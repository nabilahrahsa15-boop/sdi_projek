# PUSTAKA – Sistem Peminjaman Buku

**Kelola Buku. Mudahkan Peminjaman.** Platform terintegrasi untuk pengelolaan koleksi dan peminjaman perpustakaan kampus secara efisien, terstruktur, dan transparan.

Aplikasi Flask + SQLite ini menyediakan katalog buku, pencatatan pinjaman, pengembalian, dan ringkasan aktivitas. Katalog berisi delapan judul buku contoh dan diisi idempoten saat aplikasi mulai.

## Teknologi dan struktur

- Python 3.12, Flask, SQLite, Jinja, Bootstrap 5
- `app.py`: routes, database, transaksi, health/version/metrics
- `templates/`: dashboard, katalog, pencatatan, aktivitas
- `static/style.css`: tampilan responsif
- `tests/`: integration tests
- `Dockerfile`, `docker-compose.yml`: container dan volume persisten
- `LAPORAN.md`: ringkasan proyek, kontributor, dan alur CI/CD

## Kontributor

- [@Ariqhammam](https://github.com/Ariqhammam)
- [@bila](https://github.com/bila)

## Akun administrator dan keamanan

Mahasiswa tidak memiliki akun. Sebelum menjalankan aplikasi, atur `SECRET_KEY` dengan nilai acak panjang, `ADMIN_USERNAME`, dan `ADMIN_PASSWORD` pada `.env`. Password hanya disimpan sebagai hash Werkzeug di tabel `admins`; akun awal dibuat sekali dan konfigurasi berikutnya tidak mengganti password yang tersimpan. Untuk mengganti password, jalankan `python scripts/set_admin_password.py admin`; skrip meminta password tanpa menampilkannya, memeriksa panjang minimal 12 karakter, lalu menyimpan hash. Atur `DATABASE_PATH` terlebih dahulu jika memakai database di lokasi khusus. Aktifkan `SESSION_COOKIE_SECURE=true` saat memakai HTTPS. Formulir POST dilindungi token CSRF.

## Menjalankan lokal

1. Buat virtual environment: `python -m venv .venv`
2. Aktifkan: Windows PowerShell `.venv\Scripts\Activate.ps1`; macOS/Linux `source .venv/bin/activate`
3. Pasang dependensi: `pip install -r requirements.txt`
4. Salin konfigurasi contoh: `Copy-Item .env.example .env` (PowerShell) atau `cp .env.example .env`, lalu isi `SECRET_KEY` (misalnya hasil `python -c "import secrets; print(secrets.token_urlsafe(48))"`), `ADMIN_USERNAME`, dan `ADMIN_PASSWORD` sebelum menjalankan aplikasi, baik lokal maupun Docker
5. Jalankan: `python app.py`
6. Buka http://localhost:5000

SQLite default lokal berada di `instance/borrowings.sqlite3`. Untuk mengubahnya, set `DATABASE_PATH`. Aplikasi membaca `.env` di folder proyek tanpa mengganti environment variable yang sudah disetel. Gunakan secret acak untuk `SECRET_KEY`.

## Docker

Jalankan `docker compose up --build -d`, lalu buka http://localhost:5000. Database disimpan pada named volume `app-data`, sehingga tetap ada setelah container dibuat ulang. Hapus volume hanya jika memang ingin menghapus data: `docker compose down -v`.

Untuk mengubah password pada container, jalankan `docker compose exec web python scripts/set_admin_password.py admin`. Untuk environment lokal terpisah, gunakan project name dan file env berbeda, misalnya `docker compose -p campus-staging --env-file .env.staging up -d` dan `docker compose -p campus-production --env-file .env.production up -d`. Atur PORT yang berbeda (misalnya 5001 dan 5002); Docker Compose membuat volume berbeda per project.

## Pengujian

Jalankan `python -m pytest -q`. Tes mencakup login, proteksi halaman dan CSRF, transaksi sukses, stok tidak cukup, pengembalian satu kali, migrasi/persistensi SQLite, endpoint monitoring, dan smoke transaction.

## Halaman dan endpoint

Login admin: `/login`; dashboard: `/`; katalog: `/books`; form pinjaman: `/borrow`; riwayat: `/activity`; detail transaksi: `/activity/<id>`. Logout tersedia pada navigasi. Seluruh halaman operasional memerlukan login.

- `/health`: proses hidup
- `/ready`: koneksi database siap
- `/version`: APP_VERSION dan GIT_COMMIT
- `/metrics`: jumlah request, jumlah error 5xx, `error_rate`, `success_rate`, dan P95. Rate memakai seluruh request terukur sejak worker mulai; P95 memakai 1000 durasi terbaru. Health/readiness/version/metrics dikecualikan, sedangkan 4xx bukan error layanan. Metrik bersifat per worker (`worker_pid`, `scope=worker-local`) karena Gunicorn memakai dua worker; endpoint tidak mengklaim agregasi antar-worker.

Request ID dikirim pada header `X-Request-ID` dan log JSON memuat request_id, route, status, dan durasi. Metrik dan log adalah in-memory/stdout per proses; gunakan pengumpul eksternal bila memerlukan retensi lintas restart atau agregasi multi-worker.

## Backup dan restore

`scripts/sqlite_backup.py` menggunakan SQLite online backup API, memeriksa `integrity_check` dan foreign keys, serta tidak pernah menimpa file tujuan yang sudah ada. Backup dibuat di file sementara lalu diterbitkan secara atomik. Restore selalu membutuhkan path tujuan baru; verifikasi dilakukan sebelum dan sesudah salinan. Jangan arahkan restore ke database aktif.

### Windows lokal (PowerShell)

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
python scripts/sqlite_backup.py backup --source instance/borrowings.sqlite3 --destination "backups/borrowings-$stamp.sqlite3"
python scripts/sqlite_backup.py verify --database "backups/borrowings-$stamp.sqlite3"
python scripts/sqlite_backup.py restore --backup "backups/borrowings-$stamp.sqlite3" --destination "instance/borrowings-restored-$stamp.sqlite3"
python scripts/sqlite_backup.py verify --database "instance/borrowings-restored-$stamp.sqlite3"
```

Perintah restore menolak tujuan yang sudah ada. Untuk memakai hasil restore secara lokal, hentikan server, pastikan backup database saat ini tersedia, ubah `DATABASE_PATH` di `.env` ke file `instance/borrowings-restored-...sqlite3`, lalu mulai aplikasi kembali. File database asli tetap tersimpan.

### Docker Compose

Backup API dapat membaca database yang sedang dipakai. Simpan hasil backup di folder `backups` yang diabaikan Git:

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
$container = docker compose ps -q web
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
docker compose exec -T web python /app/scripts/sqlite_backup.py backup --source /data/borrowings.sqlite3 --destination "/tmp/borrowings-$stamp.sqlite3"
docker cp "${container}:/tmp/borrowings-$stamp.sqlite3" "backups/borrowings-$stamp.sqlite3"
python scripts/sqlite_backup.py verify --database "backups/borrowings-$stamp.sqlite3"
```

Untuk restore, gunakan nama file baru pada volume persisten. Database aktif tidak ditimpa:

```powershell
$container = docker compose ps -q web
docker cp "backups/borrowings-YYYYMMDD-HHMMSS.sqlite3" "${container}:/tmp/restore.sqlite3"
docker exec --user root $container chown 10001:10001 /tmp/restore.sqlite3
$restorePath = '/data/borrowings-restored-YYYYMMDD-HHMMSS.sqlite3'
docker compose exec -T web python /app/scripts/sqlite_backup.py restore --backup /tmp/restore.sqlite3 --destination $restorePath
docker compose exec -T web python /app/scripts/sqlite_backup.py verify --database $restorePath
```

Set `DOCKER_DATABASE_PATH` pada PowerShell ke `$restorePath` (`$env:DOCKER_DATABASE_PATH = $restorePath`), lalu jalankan `docker compose up -d --force-recreate web`. Compose menggunakan database hasil restore pada file baru; database asli tetap berada di volume. Untuk kembali, arahkan `DOCKER_DATABASE_PATH` kembali ke `/data/borrowings.sqlite3` dan recreate container lagi. Jangan menghapus backup atau file database lama sampai pemulihan diverifikasi.

## Release dan deployment

CI dan CD berada di dua workflow: `.github/workflows/ci.yml` menjalankan pemeriksaan pull request/push dan memanggil `.github/workflows/deploy.yml` untuk tag versi; workflow deployment menerbitkan image ke GHCR, deploy staging, lalu meneruskan digest yang sama ke production setelah smoke checks staging sukses. Production menggunakan GitHub Environment bernama `production`; atur required reviewers agar promosi memerlukan persetujuan. Lihat [LAPORAN.md](LAPORAN.md) untuk ringkasan proyek dan [RUNBOOK.md](RUNBOOK.md) untuk label runner, secrets, rollback, dan backup/restore.

Untuk demo UAS tanpa VPS, laptop dapat menjalankan staging dan production pada dua port lokal. Siapkan Docker Desktop dengan WSL2 Ubuntu, lalu daftarkan satu self-hosted runner Linux dengan label campus-staging dan campus-production. Runner harus aktif saat workflow berjalan. Staging menggunakan port 5001 dan production 5002; Compose memisahkan named volume SQLite. Lihat RUNBOOK.md untuk langkah lengkap. Binding default hanya ke 127.0.0.1 dan SESSION_COOKIE_SECURE=false untuk demo HTTP lokal. Untuk URL publik, gunakan HTTPS dan aktifkan cookie Secure. Deployment nyata belum dijalankan.

Versi aplikasi default `1.1.0`; set `APP_VERSION` dan `GIT_COMMIT` saat build/deploy. Hindari migrasi skema destruktif agar rollback aman.

Lihat [RUNBOOK.md](RUNBOOK.md) untuk prosedur operasional.


## Rencana versi

- `v1.0.0`: katalog, transaksi pinjam-kembali, dashboard, SQLite persisten, monitoring dan CI.
- `v1.1.0`: autentikasi admin, perlindungan CSRF, program studi/keperluan, serta detail transaksi.

Nomor versi yang berjalan tetap dibaca dari `APP_VERSION` dan dilaporkan oleh `/version`; atur nilainya sesuai tag image saat merilis.


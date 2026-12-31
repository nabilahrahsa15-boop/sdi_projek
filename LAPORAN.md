# Laporan Proyek PUSTAKA

## Identitas proyek

**PUSTAKA — Sistem Peminjaman Buku Perpustakaan Kampus** adalah aplikasi web untuk membantu petugas mencatat koleksi, peminjaman, dan pengembalian buku.

Kontributor proyek:

- [@Ariqhammam](https://github.com/Ariqhammam)
- [@bila](https://github.com/bila)

## Tujuan dan fitur

Aplikasi menyediakan autentikasi administrator, dashboard ringkasan, pencarian dan filter katalog, formulir peminjaman, riwayat transaksi, detail pinjaman, dan pencatatan pengembalian. Stok disimpan di SQLite dan diperbarui dalam transaksi database. Formulir perubahan data menggunakan token CSRF.

## Teknologi dan arsitektur

- Python 3.12 dan Flask untuk aplikasi web.
- Jinja dan CSS responsif untuk antarmuka berbahasa Indonesia.
- SQLite untuk katalog, akun admin, dan transaksi.
- Docker dan Docker Compose untuk image aplikasi dan layanan yang dapat dijalankan ulang.
- GitHub Actions untuk integrasi berkelanjutan dan deployment bertahap.

Endpoint operasional `/health`, `/ready`, `/version`, dan `/metrics` menyediakan pemeriksaan hidup, kesiapan database, identitas versi, serta metrik request.

## Alur CI/CD

Workflow dipisah menjadi dua berkas:

1. `.github/workflows/ci.yml` berjalan pada pull request, push ke `main`, dan tag versi. Workflow memasang Python 3.12, memeriksa dependensi, menjalankan pytest, membangun Docker image, lalu mencoba endpoint container. Untuk tag versi, workflow memanggil workflow deployment setelah job tes berhasil.
2. `.github/workflows/deploy.yml` adalah reusable workflow deployment. Workflow menerbitkan image ke GHCR dengan tag versi dan commit, mengambil digest image, deploy ke staging, menjalankan health/readiness/version serta smoke transaksi, lalu mempromosikan digest yang sama ke production. GitHub Environment `production` dapat memakai required reviewers.

Deployment memerlukan GitHub Environments `staging` dan `production`, secrets `APP_SECRET_KEY`, `ADMIN_USERNAME`, dan `ADMIN_PASSWORD`, serta self-hosted runner Linux dengan label `campus-staging` dan `campus-production`. Konfigurasi ini ada di workflow/runbook; deployment eksternal perlu dijalankan dari repository GitHub yang terhubung dan runner yang aktif.

## Menjalankan lokal

Dengan virtual environment aktif, jalankan `python app.py`, lalu buka <http://localhost:5000>. Aplikasi membaca konfigurasi administrator dan secret dari `.env`; file tersebut tidak disertakan ke image dan tidak boleh dipublikasikan.

## Verifikasi

Server lokal telah dijalankan pada port 5000. Pemeriksaan manual pada `/health`, `/ready`, `/version`, dan halaman `/login` berhasil merespons. Versi yang dilaporkan adalah `1.1.0`.

Workflow CI memuat pytest dan pemeriksaan image, tetapi hasil eksekusi GitHub Actions tidak dapat diklaim dari workspace ini. Job deploy staging/production juga belum diverifikasi pada runner GitHub; diperlukan akses repository, environment, secrets, serta runner yang disebutkan di atas.

## Kesimpulan

PUSTAKA sudah memiliki fitur peminjaman inti, antarmuka responsif, penyimpanan persisten, dan pemisahan workflow CI serta deployment. Tahap berikutnya untuk bukti rilis adalah menghubungkan workflow ke repository GitHub, menyiapkan environment dan runner, lalu menjalankan tag versi dan menyimpan hasil job serta smoke test.


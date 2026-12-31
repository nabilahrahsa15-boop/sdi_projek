# Runbook Operasional PUSTAKA

Prosedur ini adalah panduan untuk environment demo. Uji di salinan staging sebelum menjalankan pada target production demo.

## Deployment gratis pada laptop (sesuai UAS)

PDF UAS memperbolehkan laptop kelompok sebagai environment utama; VPS hanya tambahan. Untuk menjalankan dua environment secara lokal:

1. Pasang Docker Desktop dengan WSL2 dan distro Ubuntu, lalu aktifkan integrasi Docker Desktop untuk distro tersebut.
2. Buat GitHub Environments staging dan production. Tambahkan secrets terpisah pada masing-masing environment: APP_SECRET_KEY (minimal 32 karakter), ADMIN_USERNAME, dan ADMIN_PASSWORD (minimal 12 karakter).
3. Workflow ini memakai port 5001 untuk staging dan 5002 untuk production, serta mengikat port hanya ke 127.0.0.1. SESSION_COOKIE_SECURE disetel false untuk demo HTTP lokal.
4. Daftarkan satu GitHub Actions self-hosted runner di Ubuntu/WSL dengan kedua label campus-staging dan campus-production. Job production berjalan sesudah staging; pasang required reviewers pada Environment production.
5. Batasi siapa yang boleh membuat tag rilis. Job tes pull request tetap berjalan pada runner GitHub-hosted. Jangan biarkan laptop tidur saat workflow deployment berjalan.
6. Workflow CI di `.github/workflows/ci.yml` memanggil reusable workflow `.github/workflows/deploy.yml` untuk tag rilis yang lolos tes. Image diterbitkan ke GHCR, staging menjalankan smoke test, lalu production menerima digest image yang sama sesudah approval environment.

Docker Compose menggunakan project berbeda untuk staging dan production, sehingga named volume SQLite keduanya terpisah. File .env.staging dan .env.production harus berisi konfigurasi masing-masing dan tetap diabaikan Git. Data database utama lokal tidak disalin otomatis ke environment demo.

Laptop ini bukan hosting publik dan aplikasi tidak tersedia saat laptop mati. Untuk URL publik, siapkan HTTPS/reverse proxy dan ubah SESSION_COOKIE_SECURE menjadi true sebelum deployment. Jika repository publik, batasi akses tag rilis dan jangan jalankan kode pull request yang tidak dipercaya pada self-hosted runner.

## Release

1. Siapkan GitHub Environments bernama `staging` dan `production`. Pasang required reviewers pada `production` agar promosi menunggu persetujuan.
2. Daftarkan self-hosted runner Linux Docker yang persisten dengan label `campus-staging` dan `campus-production`; pada mode laptop, satu runner Ubuntu/WSL memakai kedua label dengan port berbeda; pada dua host, daftarkan satu runner per host. Compose memisahkan volume berdasarkan project. Batasi izin membuat tag `v*` kepada release maintainers.
3. Tambahkan environment secrets `APP_SECRET_KEY` (minimal 32 karakter), `ADMIN_USERNAME`, dan `ADMIN_PASSWORD` (minimal 12 karakter) pada kedua environment.
4. Buat tag semantik seperti `v1.1.0`. Workflow CI menjalankan tes/build dan memanggil workflow deployment, yang menerbitkan image bertag versi serta commit; staging kemudian menarik image berdasarkan digest.
5. Workflow menguji `/health`, `/ready`, dan `/version` di staging, lalu menjalankan `scripts/smoke_transactions.py` di container. Skrip membuat database SQLite sementara, menguji login/pinjam/kembali dan perubahan stok, kemudian menghapus database itu. Jika sukses, job production menunggu persetujuan GitHub Environment lalu mempromosikan digest yang sama.
6. Catat commit SHA, digest, waktu deploy, hasil smoke test, dan durasi recreate.

`scripts/deploy-compose.sh` memisahkan project dan volume berdasarkan target (`buku-kampus-staging` / `buku-kampus-production`) serta menyimpan image sukses terakhir di state directory runner. Jika smoke check gagal, ia mengembalikan image sebelumnya. Untuk rollback manual, jalankan `scripts/rollback-compose.sh` pada runner target setelah GHCR login, dengan environment secrets yang sama dan `APP_VERSION` versi sebelumnya.

## Rollback versi aplikasi

1. Identifikasi digest terakhir yang diketahui baik.
2. Catat versi saat ini, lalu set image ke digest sebelumnya.
3. Recreate layanan melalui job/skrip deploy.
4. Verifikasi `/ready`, `/version`, dan transaksi bisnis pinjam-kembali.
5. Catat waktu deteksi, tindakan, durasi pemulihan, dan hasil. Restart image yang sama bukan rollback versi.

Skema tabel hanya memakai migrasi tambah-kolom yang mempertahankan baris lama. Jangan menghapus volume saat rollback.

## Backup dan restore data

1. Buat backup memakai `scripts/sqlite_backup.py backup`; skrip memakai SQLite backup API sehingga snapshot konsisten saat aplikasi aktif.
2. Simpan hasil di lokasi terpisah yang tidak disinkronkan ke Git. Skrip menolak menimpa backup yang sudah ada.
3. Jalankan `verify` pada backup. Lanjutkan hanya jika integrity check lulus dan foreign-key violations bernilai nol.
4. Pulihkan dengan `restore --backup ... --destination <path-baru>`. Tujuan yang sudah ada ditolak; database aktif tidak diganti.
5. Verifikasi hasil restore dan jumlah record sebelum memilihnya sebagai database aktif. Di Docker, arahkan `DOCKER_DATABASE_PATH` ke file baru lalu recreate service; file/database lama tetap disimpan untuk rollback.
6. Catat waktu, ukuran, hasil pemeriksaan, dan jumlah record. Rollback image dan restore database adalah prosedur berbeda.

Contoh perintah PowerShell lokal dan Docker ada pada bagian Backup dan restore di README.

## Troubleshooting

- `/health` gagal: proses/container tidak merespons; periksa status container dan log.
- `/health` berhasil, `/ready` gagal: periksa mount volume, izin tulis user container, dan path DATABASE_PATH.
- Stok tidak berubah: cari request ID pada log, cek status transaksi, lalu jangan ulangi transaksi sebelum memeriksa database.
- Container restart dan data hilang: pastikan volume Compose yang sama terpasang; jangan memakai `down -v`.
- Error 5xx/latency: periksa `/metrics` dan log JSON. Metrik aplikasi bersifat in-memory per proses dan reset saat proses restart.

## Drill yang masih perlu dijalankan per environment

Buktikan CI menolak tes gagal, fault 503 terkontrol khusus staging, persetujuan production, rollback image, backup/restore pada salinan, serta persistensi setelah recreate container. Lampirkan waktu, versi/digest, bukti sebelum-sesudah, dan postmortem singkat. Workflow dan skrip sudah disiapkan, tetapi belum dijalankan karena akses repo, environments, runner, dan host belum tersambung pada workspace ini.


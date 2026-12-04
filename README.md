# Nongkee untuk web

Aplikasi Django untuk menemukan teman belajar dan ruang kosong di Fasilkom UI. Versi desktop Tkinter mengakses API dari server yang sama sehingga akun, jadwal, dan pertemanan tersinkron. [Repositori desktop](https://github.com/imanuelsp/nongkee-desktop)

## Menjalankan server lokal

Gunakan Python 3.12 atau lebih baru. Dari direktori repositori di PowerShell jalankan:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Buka [Nongkee lokal](http://127.0.0.1:8000/). Jalankan pengujian dengan `python manage.py test` di lingkungan virtual. Pengaturan bawaan ditujukan untuk pengembangan lokal.

## Alur pengguna

- **Open Meets** menampilkan pertemuan yang masih berlangsung atau akan datang. Pilih kartu tambah untuk menentukan judul, topik, aturan bergabung, waktu, dan ruang. Dari kartu detail, peserta bisa bergabung atau mengirim permintaan. Host dapat menerima permintaan atau membatalkan meet.
- **Kelas Kosong** menampilkan ketersediaan berdasarkan hari, jam WIB, gedung, jadwal di `meets/data/timetable.json`, dan reservasi Nongkee. Jadwal diimpor dari SIAK (lihat **Memperbarui jadwal dari SIAK**) dan perlu diperbarui setiap semester.
- **Friends** memakai username unik (@username). Kartu teman menampilkan rombel dan minat bersama. Penerima menekan **Terima** agar kedua akun tampil sebagai teman.
- Pilih **Sign in → Create account** untuk mendaftar dengan email, nama tampilan, dan kata sandi. Buka **Profil** di kanan atas untuk mengubah username, nama, foto, rombel, dan minat. Kelas berikutnya dihitung dari jadwal mingguan dalam WIB. Untuk akun lama berbasis username, administrator perlu mengisi email unik dari pemilik akun melalui Django admin agar data meet dan pertemanannya tetap terhubung.

## Memperbarui jadwal dari SIAK

1. Login ke SIAK, buka **Jadwal Kuliah Keseluruhan**, pilih satu program studi, lalu simpan halamannya dengan **Ctrl+S → Webpage, HTML only**. Ulangi untuk setiap program studi (misalnya IK, SI, KKI, AI, IK S2).
2. Cek dulu tanpa mengubah apa pun:

   ```powershell
   .\.venv\Scripts\python.exe manage.py import_siak --dry-run "$HOME\Downloads\JadwalIK.htm" "$HOME\Downloads\jadwalSI.htm"
   ```

   Perintah ini menampilkan jumlah jadwal, ruang baru, ruang yang hilang, dan baris yang tidak terbaca.
3. Jalankan lagi tanpa `--dry-run` untuk menulis `meets/data/timetable.json`, lalu restart server.

Impor **mengganti** daftar ruang akademik dan jadwal kelas dengan isi file SIAK. Ruang santai (`casual`) tetap. Jadwal yang sama dari beberapa file hanya disimpan sekali. Jangan commit file `.htm` dari SIAK karena bisa memuat data akun; pola `jadwal*.htm` sudah ada di `.gitignore`.

## Verifikasi mahasiswa UI

Di Profil, **Verifikasi mahasiswa UI** menjelaskan ketersediaan layanan. Pada rilis ini integrasi resmi belum tersedia dan status selalu **Belum terverifikasi**, termasuk untuk alamat email UI.

Untuk mengaktifkannya, pengelola perlu mendaftarkan aplikasi pada penyelenggara SSO UI, memperoleh protokol serta alamat layanan resmi, mendaftarkan callback HTTPS, dan mendapatkan izin membaca atribut atau layanan resmi yang mengonfirmasi status mahasiswa aktif. Simpan kredensial aplikasi di server sesuai ketentuan penyedia. Implementasikan callback pada backend sesuai protokol yang disetujui, validasi respons resmi dan kaitkan identitas yang dikembalikan ke sesi pengguna yang memulai verifikasi. Simpan hasil positif hanya setelah konfirmasi status mahasiswa. Kedua klien kemudian membaca hasil yang sama dari backend. Konfigurasi saja belum mengaktifkan fitur ini.

## Login Google dengan Firebase Authentication

1. Daftarkan aplikasi Web di Firebase Project Settings. Di Authentication → Sign-in method, aktifkan Google dan pilih email dukungan. Tambahkan hostname aplikasi (atau localhost untuk pengembangan) ke Authorized domains.
2. Isi FIREBASE_API_KEY, FIREBASE_AUTH_DOMAIN, FIREBASE_PROJECT_ID dan FIREBASE_APP_ID dengan konfigurasi **Web app** dari proyek yang sama. Untuk server lokal, ekspor sebagai environment variables sebelum menjalankan Django. Compose membaca file .env di samping compose.yaml.
3. Sediakan Application Default Credentials di server dengan izin membaca pengguna Firebase Authentication untuk pemeriksaan pencabutan token. Pada infrastruktur Google, gunakan identitas runtime. Untuk server lain, simpan file service account di luar repositori dan berikan path melalui GOOGLE_APPLICATION_CREDENTIALS (atau override Compose di bawah). Jangan menaruh file kredensial di static, Git, atau aplikasi desktop.
4. Buka Sign in → Lanjutkan dengan Google. Email lama harus masuk dengan kata sandi terlebih dahulu dan memilih **Hubungkan Google** di Profil. Firebase UID mengikat login berikutnya. Akun baru memperoleh username sementara yang dapat diganti. Login Google tidak mengubah status mahasiswa UI.
5. Di desktop, autentikasi berjalan di browser sistem. Tempel kode yang ditampilkan ke jendela desktop yang memulai login. Kode berlaku tiga menit, terikat ke permintaan desktop tersebut, dan hanya bisa dipakai sekali.

Panduan resmi: [Google Sign-In](https://firebase.google.com/docs/auth/web/google-signin) dan [verifikasi ID token](https://firebase.google.com/docs/auth/admin/verify-id-tokens).

## Deployment HTTPS dengan Docker Compose

Konfigurasi ini untuk satu server Linux dengan Docker Compose, penyimpanan persisten, dan domain yang DNS-nya mengarah ke server. Buka port 80 dan 443 untuk Caddy. Caddy mengurus sertifikat dan meneruskan HTTPS ke Gunicorn. Django melayani aset melalui WhiteNoise. Database SQLite, foto thumbnail dan sesi disimpan di volume campus_data. Buat backup SQLite konsisten beserta volume sebelum perubahan produksi.

Salin .env.example menjadi .env. Isi DOMAIN dan DJANGO_SECRET_KEY (buat dengan `python -c "import secrets; print(secrets.token_urlsafe(64))"`). Lengkapi konfigurasi Firebase di atas. Jika menggunakan file service account, isi FIREBASE_CREDENTIALS_FILE dengan path absolut file yang bisa dibaca user container UID 10001, kemudian jalankan:

```sh
docker compose -f compose.yaml -f compose.firebase.yaml up --build -d
```

Jika host menyediakan Application Default Credentials, gunakan `docker compose up --build -d`. Migrasi berjalan saat startup. Tanpa konfigurasi Firebase, login email tetap berfungsi. Buka domain melalui HTTPS dan arahkan NONGKEE_URL di klien desktop ke URL tersebut. Untuk menguji rilis, periksa login, hubungkan Google dari akun lama, unggah foto, kirim undangan antar-username dan cocokkan rombel dari dua akun. Jadwal mingguan pada profil berasal dari ekspor lokal, termasuk saat libur akademik.

## Catatan Perubahan

### Pembaruan GUI Friends (`meets`)
- **Pengelompokan & filter**: Daftar koneksi kini dipisah menjadi **Permintaan masuk**, **Teman**, dan **Terkirim**, lengkap dengan kolom pencarian (`#friend-search`), tab status, serta filter **Sedang di Meet** ([`meets/templates/meets/friends.html`](meets/templates/meets/friends.html), [`meets/static/meets/nongkee.js`](meets/static/meets/nongkee.js)).
- **Saran teman & salin username**: Menambahkan rekomendasi teman berdasarkan kesamaan rombel dan minat (`friend_suggestions` di [`meets/social.py`](meets/social.py)) serta kartu **Username kamu** dengan tombol **Salin username**.
- **Status Meet aktif & jadwal kelas berikutnya**: Kartu teman yang sudah berteman menampilkan tautan langsung ke meet aktif yang sedang diikuti/dibuat (`_active_meets_by_user`) dan informasi kelas berikutnya (`next_class`).
- **Ajak Nongkee & Hapus teman**: Tombol **Ajak Nongkee** membuka modal pembuatan meet langsung dari halaman Friends (`create_modal_context` di [`meets/views.py`](meets/views.py)) dengan judul terisi otomatis, serta dukungan `action="unfriend"` dengan konfirmasi.
- **Tampilan & pengujian**: Pembaruan tata letak grid 2 kolom responsif dan chip di [`meets/static/meets/nongkee.css`](meets/static/meets/nongkee.css), serta penambahan uji `test_friends_suggestions_active_meet_and_unfriend` di [`meets/tests.py`](meets/tests.py).

### Pembaruan Kelas Kosong (`meets`)
- **Kosong sampai jam**: Ruang yang kosong kini menampilkan sampai jam berapa ruang itu tetap kosong pada hari yang sama ("Kosong sampai 10:00" atau "Kosong sampai akhir hari"), dihitung dari kelas berikutnya di `timetable.json` dan reservasi Nongkee berikutnya (`next_uses` di [`meets/timetable.py`](meets/timetable.py)). Info ini tampil di katalog Kelas Kosong dan di pemilih ruang saat membuat meet ([`meets/templates/meets/room_cards.html`](meets/templates/meets/room_cards.html)).
- **Cari ruang**: Kolom pencarian (`#room-search`) di halaman Kelas Kosong menyaring kartu ruang berdasarkan nama, dan tetap berlaku saat hari, jam, atau gedung diganti ([`meets/templates/meets/home.html`](meets/templates/meets/home.html), [`meets/static/meets/nongkee.js`](meets/static/meets/nongkee.js)).
- **Ringkasan & urutan**: Di atas daftar tampil jumlah ruang kosong ("22 dari 30 ruang kosong pada 08:00 - 10:00"). Ruang kosong diurutkan dari yang paling lama kosong, lalu ruang terpakai di bawah ([`meets/views.py`](meets/views.py), `room_options` di [`meets/timetable.py`](meets/timetable.py)).
- **Pengujian**: Menambahkan uji `FreeUntil` (jam kosong, urutan, ringkasan, dan kolom pencarian) di [`meets/tests.py`](meets/tests.py).
- **Impor jadwal SIAK**: Perintah `manage.py import_siak` ([`meets/management/commands/import_siak.py`](meets/management/commands/import_siak.py), parser di [`meets/siak.py`](meets/siak.py)) mengubah halaman SIAK Jadwal Kuliah Keseluruhan menjadi `timetable.json`. Jadwal semester Gasal 2026/2027 (24/08–18/12/2026) dari prodi IK, SI, KKI, AI, dan IK S2 sudah diimpor: 422 jadwal di 41 ruang. Diuji oleh `SiakImport` di [`meets/tests.py`](meets/tests.py).
- **Jadwal harian per ruang**: Setiap kartu ruang di Kelas Kosong punya bagian **Jadwal <hari>** yang bisa dibuka. Isinya garis waktu 08:00–18:00 (merah = kelas, kuning = meet Nongkee, hijau = kosong, kotak hitam = waktu yang dipilih) dan daftar lengkapnya (`day_uses`, `room_day` di [`meets/timetable.py`](meets/timetable.py), [`meets/templates/meets/room_cards.html`](meets/templates/meets/room_cards.html)). Pemilih ruang dan API desktop tidak berubah. Diuji oleh `RoomDaySchedule` di [`meets/tests.py`](meets/tests.py).

### Integrasi `nongkee-v2` & Profil Kontak Teman (`meets`)
- **Integrasi cabang `nongkee-v2` dan `kelas-kosong-sampai-jam`**: Menggabungkan pembaruan katalog Kelas Kosong (`kelas-kosong-sampai-jam`) serta fitur radar status dari `nongkee-v2` ke arsitektur `StudentProfile` dan `FriendRequest` yang sudah ada.
- **Radar status langsung & filter aktivitas**: Menambahkan `get_user_status` di [`meets/timetable.py`](meets/timetable.py) untuk menampilkan status **Sedang Meet**, **Sedang Kuliah**, atau **Free** pada profil sendiri maupun kartu teman, mengurutkan teman berdasarkan prioritas aktivitas, serta menambahkan tombol filter **Sedang di Meet**, **Sedang Kuliah**, dan **Free** di [`meets/templates/meets/friends.html`](meets/templates/meets/friends.html).
- **Bidang kontak & profil tambahan**: Menambahkan `major`, `custom_status`, `bio`, `whatsapp`, `line_id`, `instagram_handle`, `github_handle`, dan `website_url` ke `StudentProfile` ([`meets/models.py`](meets/models.py), migrasi `0004`) dan form **Profil** ([`meets/profiles.py`](meets/profiles.py), [`meets/templates/meets/profile.html`](meets/templates/meets/profile.html)).
- **Klik teman untuk melihat profil & kontak**: Mengklik kartu teman (atau tombol **Lihat Profil**) membuka modal profil teman ([`meets/templates/meets/friend_detail.html`](meets/templates/meets/friend_detail.html), endpoint `/friends/<id>/` di [`meets/social.py`](meets/social.py)) yang menampilkan informasi kontak yang telah diisi (`WhatsApp / HP`, `LINE ID`, `Instagram`, `GitHub`, `Website`, `Email`) lengkap dengan tautan dan tombol salin, status kuliah/meet aktif, daftar kelas & minat, serta tombol **Ajak Nongkee**.
- **Pengujian**: Menambahkan uji profil kontak teman, privasi non-teman (404), serta filter/status langsung di [`meets/tests.py`](meets/tests.py).
- **Cabang `Friends-Changes`**: Menggabungkan versi terbaru `main` (termasuk `impor-jadwal-siak`, `kelas-kosong-sampai-jam`, `jadwal-harian-ruang`, dan `sidebar-pill-ikon`) dengan fitur profil kontak teman. Semua kontak yang diisi teman di bagian **Informasi Kontak** pada halaman Profil (WhatsApp / HP, LINE ID, Instagram, GitHub, Website / LinkedIn) beserta email, jurusan, status, dan bio tampil saat profil teman diklik, dan setiap kontak kini memiliki tombol **Salin**.

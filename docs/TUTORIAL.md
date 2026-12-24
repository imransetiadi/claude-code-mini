# Tutorial Lengkap CodeBoy

[English](TUTORIAL.en.md) · **Bahasa Indonesia**

Panduan ini membawamu dari nol sampai memakai fitur lanjutan: agent background, `/goal`, dan mode sekali
jalan untuk script/CI. Contoh-contohnya diambil dari pemakaian nyata di macOS dan Ubuntu 26.04. Pemakai Windows 11:
lihat bagian 2.3 dan 3.5.

> Mau langsung coba? Bagian 2–4 sudah cukup (± 10 menit). Bagian lain bisa dibaca sambil jalan.

## Daftar isi

1. [Kenalan dulu](#1-kenalan-dulu)
2. [Persiapan](#2-persiapan)
3. [Instalasi](#3-instalasi)
   - [3.8 Aplikasi dengan jendela sendiri](#38-aplikasi-dengan-jendela-sendiri)
4. [Sesi pertama](#4-sesi-pertama)
5. [Membaca layar](#5-membaca-layar)
6. [Izin dan mode izin](#6-izin-dan-mode-izin)
7. [Cara mengetik pesan](#7-cara-mengetik-pesan)
8. [Mengendalikan Claude saat bekerja](#8-mengendalikan-claude-saat-bekerja)
9. [Mengelola percakapan](#9-mengelola-percakapan)
10. [Model, effort, dan biaya](#10-model-effort-dan-biaya)
11. [Agent dan command di background](#11-agent-dan-command-di-background)
12. [/goal: kerja terus sampai beres](#12-goal-kerja-terus-sampai-beres)
13. [Mode sekali jalan (-p) untuk script dan CI](#13-mode-sekali-jalan--p-untuk-script-dan-ci)
14. [Perintah bawaan Claude Code dan perintah custom](#14-perintah-bawaan-claude-code-dan-perintah-custom)
15. [Konfigurasi per proyek](#15-konfigurasi-per-proyek)
16. [Memakai di server Ubuntu lewat SSH](#16-memakai-di-server-ubuntu-lewat-ssh)
17. [Update dan uninstall](#17-update-dan-uninstall)
18. [Troubleshooting](#18-troubleshooting)
19. [FAQ](#19-faq)
20. [Git: perubahan, commit, pull request, worktree](#20-git-perubahan-commit-pull-request-worktree)
21. [Percakapan paralel (GUI dan terminal)](#21-percakapan-paralel-gui-dan-terminal)
22. [Alat tambahan: batas biaya, notifikasi, pencarian, issue, antrean](#22-alat-tambahan-batas-biaya-notifikasi-pencarian-issue-antrean)
23. [Lampiran](#23-lampiran)

---

## 1. Kenalan dulu

**CodeBoy** adalah asisten coding untuk terminal, browser, atau jendelanya sendiri, yang memakai mesin Claude Code (lewat
[Claude Agent SDK](https://pypi.org/project/claude-agent-sdk/)), dengan beberapa perbedaan:

- **Selalu memakai API key** (`ANTHROPIC_API_KEY`), jadi biayanya dibayar per pemakaian lewat Claude Console. Kalau
  ternyata mesin Claude memakai sumber login lain (mis. langganan Claude Pro/Max), CodeBoy langsung
  berhenti supaya tagihan tidak nyasar ke kuota langganan.
- **Tampilan dua bahasa.** Bawaannya bahasa Inggris; ganti ke bahasa Indonesia dengan `/language id`
  (sekali saja, diingat untuk terminal dan GUI masing-masing). Lihat [bagian 3.6](#36-memilih-bahasa-tampilan).
- **Satu file Python.** Library-nya dipasang ke virtualenv sendiri, tanpa sudo dan tanpa pip global.

> **Dulu namanya claude-code-mini?** Betul, sampai versi 1.9.0. Update membawa nama barunya dan tidak mengubah yang lain:
> percakapan, API key, dan setelanmu tetap di tempatnya, di folder yang masih memakai nama lama, dan perintah
> `claude-code-mini` tetap jalan di samping `codeboy`.

Di dalamnya Claude bisa melakukan hal yang sama seperti di Claude Code: membaca dan mengedit file (dengan diff
bernomor baris), menjalankan command, membuat todo list, memakai sub-agent, menjalankan agent/command di
background, plan mode, `/goal`, `/rewind`, dan melanjutkan percakapan lama. Token, biaya, dan pemakaian konteks
selalu terlihat.

Alurnya:

```text
kamu ─▶ CodeBoy ─▶ Claude Agent SDK ─▶ mesin Claude Code ─▶ API Anthropic
        (tampilan, izin,     (library Python)    (ikut terpasang)
         status, biaya)
```

## 2. Persiapan

| Kebutuhan | Keterangan |
|---|---|
| Sistem operasi | macOS, Linux, atau Windows 11 (diuji di macOS, Ubuntu 26.04, dan Windows) |
| Python | 3.10 atau lebih baru |
| git | untuk mengambil kode dan update |
| API key Anthropic | dari Claude Console (bagian 2.4) |
| Internet | ke `api.anthropic.com`, dan ke PyPI saat instalasi |

### 2.1 macOS

Python bawaan macOS (`/usr/bin/python3`) masih versi 3.9, terlalu lama. Pasang Python baru lewat
[Homebrew](https://brew.sh):

```bash
brew install python git
python3 --version   # harus 3.10 ke atas
```

Kalau `python3 --version` masih menunjukkan 3.9, panggil Python Homebrew langsung: `/opt/homebrew/bin/python3`
(Apple Silicon) atau `/usr/local/bin/python3` (Intel).

### 2.2 Ubuntu / Debian

```bash
sudo apt update && sudo apt install -y python3 python3-venv git
```

`python3-venv` wajib di Ubuntu; tanpa itu pembuatan virtualenv gagal. `tmux` tidak wajib, tapi berguna di
server (bagian 16).

### 2.3 Windows 11

Buka **Windows Terminal** (terminal bawaan Windows 11), lalu pasang Python dan Git lewat `winget`:

```powershell
winget install -e --id Python.Python.3.13
winget install -e --id Git.Git
```

Tutup lalu buka lagi Windows Terminal supaya `py` dan `git` terbaca, lalu cek:

```powershell
py --version    # harus 3.10 ke atas
git --version
```

- **Git for Windows sangat disarankan.** Mesin Claude Code menjalankan command lewat Git Bash kalau menemukannya.
  Tanpa Git, Claude memakai PowerShell, dan baris aktivitasnya menjadi `● PowerShell(…)`, bukan `● Bash(…)`.
- Pakai perintah `py` (Python Launcher), bukan `python`: di Windows yang belum punya Python, `python` membuka
  Microsoft Store.
- **Windows di ARM** (mis. laptop Snapdragon): paket `claude-agent-sdk` hanya membawa mesin Claude Code untuk x64.
  Pasang Python versi x64, atau pasang mesinnya sendiri dengan `irm https://claude.ai/install.ps1 | iex`.
  `--setup` memberi tahu kalau mesinnya belum ada.

### 2.4 Membuat API key

1. Buka [Claude Console](https://platform.claude.com) (alamat lama `console.anthropic.com` otomatis diarahkan ke
   sana), lalu masuk atau daftar.
2. Isi kredit atau atur billing. API dibayar per token.
3. Buka halaman [API keys](https://platform.claude.com/settings/keys), buat key baru, lalu salin key-nya (diawali
   `sk-ant-`). Key hanya ditampilkan sekali.

> Perlakukan API key seperti password: jangan di-commit ke git, jangan ditempel di chat, issue, atau screenshot.

## 3. Instalasi

### 3.0 Cara tercepat: installer sekali jalan

Installer menyiapkan semuanya, lalu meminta API key di akhir. Siapkan dulu API key-nya ([bagian 2.4](#24-membuat-api-key)),
lalu jalankan satu baris ini. Di macOS dan Linux (terminal):

```bash
curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | bash
```

Di Windows 11, di **PowerShell** (tekan tombol Windows, ketik `PowerShell` atau `Terminal`, lalu Enter):

```powershell
irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex
```

> **Di Windows hanya lewat PowerShell.** `irm` dan `iex` adalah perintah PowerShell; di terminal bash di Windows
> (terminal lokal MobaXterm, Git Bash, Cygwin) baris ini gagal dengan `irm: command not found`. Sesudah terpasang,
> jalankan CodeBoy di Windows Terminal (PowerShell, atau Git Bash di dalam Windows Terminal), bukan di
> terminal lokal MobaXterm atau jendela Git Bash terpisah. Di WSL, pakai baris macOS/Linux: versi Linux-nya
> dipasang di dalam WSL.

Installer berbahasa Inggris. Supaya pesan installer (dan tampilan CodeBoy sesudahnya) berbahasa
Indonesia, jalankan dengan `CCMINI_LANG=id`:

```bash
curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | CCMINI_LANG=id bash
```

```powershell
$env:CCMINI_LANG = "id"; irm https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.ps1 | iex
```

Saat muncul `Tempel API key` (dalam bahasa Inggris: `Paste your API key`), tempel key-nya lalu tekan Enter. Key tidak tampil di layar. Installer mengecek key ke
Anthropic lewat permintaan gratis; key yang ditolak (`Key ditolak Anthropic (401)`) diminta lagi, maksimal tiga kali,
dan Enter kosong melewati langkah ini. Setelah muncul `codeboy siap dipakai`, buka terminal baru (di Windows
cukup jendela yang sama), masuk ke folder proyek, lalu jalankan `codeboy`. Lanjut ke
[bagian 4](#4-sesi-pertama).

Yang dikerjakan installer:

1. Mencari Python 3.10+. Kalau belum ada, setelah bertanya, memasangnya lewat Homebrew (macOS), `apt-get`
   (Ubuntu/Debian, pakai sudo), winget (Windows), atau [uv](https://docs.astral.sh/uv/) ke folder home tanpa sudo.
   Di Windows, installer juga menawarkan Git for Windows (lihat [bagian 2.3](#23-windows-11)).
2. Mengunduh `claude-code-mini.py` lalu menjalankan `--setup`, sama seperti [bagian 3.1](#31-ambil-kode-dan-pasang).
   Unduhan yang terputus tidak akan menimpa instalasi yang sudah jalan.
3. Menaruh `~/.local/bin` di PATH: lewat blok kecil bertanda `# >>> claude-code-mini >>>` di akhir `~/.zshrc`,
   `~/.bashrc` atau `~/.bash_profile`; di Windows lewat PATH user.
4. Menyimpan API key di `~/.config/claude-code-mini/api_key`, yang hanya bisa dibaca akunmu dan dimuat oleh blok tadi.
   Di Windows, key disimpan sebagai environment variable user `ANTHROPIC_API_KEY`.

Update ke versi terbaru: `codeboy --update`, atau jalankan perintah yang sama lagi; key yang sudah
tersimpan tidak ditanya lagi. Untuk mengganti key: `codeboy --set-key` (bagian 17.1).
Tanpa terminal (CI, Docker), installer tidak bertanya apa pun dan melewati API key.

Ingin membaca script-nya dulu? Unduh dengan `curl -fsSLO https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh`,
baca, lalu jalankan `bash install.sh`. Cara manual di bawah tetap bisa dipakai, sekaligus menjelaskan apa yang
dikerjakan installer.

> Di Windows 11, lewati 3.1–3.4 dan ikuti [bagian 3.5](#35-windows-11).

### 3.1 Ambil kode dan pasang

```bash
git clone https://github.com/imransetiadi/claude-code-mini.git
cd claude-code-mini
python3 claude-code-mini.py --setup
```

`--setup` mengerjakan semuanya sekaligus:

1. Membuat virtualenv di `~/.local/share/claude-code-mini/venv`.
2. Memasang `claude-agent-sdk` (sudah membawa mesin Claude Code), `rich`, dan `prompt_toolkit` (plus `gnureadline`
   di macOS kalau paket siap pakainya ada untuk Python-mu; opsional).
3. Menyalin script ke `~/.local/share/claude-code-mini/claude-code-mini.py`.
4. Membuat perintah `~/.local/bin/codeboy`.
5. Mengecek PATH dan API key. Kalau ada yang belum beres, ditampilkan perintah untuk membereskannya.

Contoh output di Ubuntu 26.04 yang masih bersih:

```text
→ Membuat virtualenv di /home/dev/.local/share/claude-code-mini/venv …
→ Memasang claude-agent-sdk>=0.2.178,<0.3, rich>=13,<16, prompt_toolkit>=3.0.40,<4 …
✓ Library terpasang (/home/dev/.local/share/claude-code-mini/venv)
✓ Perintah codeboy dibuat (/home/dev/.local/bin/codeboy → /home/dev/.local/share/claude-code-mini/claude-code-mini.py)
! ~/.local/bin belum ada di PATH. Jalankan ini (sekali saja):
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
! ANTHROPIC_API_KEY belum di-set. Simpan sekali dengan (key tidak tampil di layar):
    /home/dev/.local/bin/codeboy --set-key

Coba: codeboy /path/ke/repo
Versi baru (setelah git pull / edit claude-code-mini.py) dipasang dengan: python3 /home/dev/claude-code-mini/claude-code-mini.py --setup
```

`✓` berarti beres, `!` berarti masih ada yang perlu kamu kerjakan (perintahnya ada di bawahnya), dan `✗` berarti error.

### 3.2 Tambahkan `~/.local/bin` ke PATH (kalau diminta)

Jalankan perintah yang ditampilkan `--setup`. Untuk macOS (zsh):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

Untuk Ubuntu (bash):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && source ~/.bashrc
```

### 3.3 Simpan API key (sekali saja)

```bash
codeboy --set-key
```

Tempel key-mu saat diminta `Tempel API key baru` lalu Enter. Key tidak tampil di layar dan tidak masuk riwayat
shell. CodeBoy mengeceknya dulu ke Anthropic (gratis), lalu menyimpannya di
`~/.config/claude-code-mini/api_key`, yang hanya bisa dibaca akunmu. File itu dibaca CodeBoy sendiri setiap
kali `ANTHROPIC_API_KEY` tidak di-set, jadi tidak perlu mengubah `~/.zshrc` atau `~/.bashrc`. Kalau nanti ingin
mengganti key, lihat bagian 17.1.

### 3.4 Cek instalasi

```bash
codeboy --help
```

Kalau muncul `usage: CodeBoy …`, instalasi selesai. Untuk menguji key-nya sekalian, kirim satu permintaan
dengan model termurah:

```bash
codeboy -p "Jawab satu kata: halo" --model haiku
```

> **Tanpa `--setup`?** `python3 claude-code-mini.py` juga bisa dijalankan langsung. Kalau library belum ada, kamu
> akan ditawari memasangnya (`Pasang otomatis ke …? [Y/n]`). Hanya saja, perintah `codeboy` baru dibuat
> oleh `--setup`.

> Perintah `codeboy` menjalankan **salinan** script di `~/.local/share/claude-code-mini/`. Setelah
> `git pull` atau mengedit file di folder clone, jalankan `python3 claude-code-mini.py --setup` lagi (bagian 17).

### 3.5 Windows 11

Semua perintah di bawah dijalankan di PowerShell, di Windows Terminal:

```powershell
git clone https://github.com/imransetiadi/claude-code-mini.git
cd claude-code-mini
py claude-code-mini.py --setup
```

`--setup` mengerjakan hal yang sama seperti di bagian 3.1, dengan lokasi Windows: library dan salinan script di
`%USERPROFILE%\.local\share\claude-code-mini`, dan perintah `codeboy.exe` di `%USERPROFILE%\.local\bin`.
Setup juga mengecek mesin Claude Code dan Git Bash, lalu mencetak perintah untuk yang masih kurang. Jalankan sekali saja.
Yang pertama menambahkan `.local\bin` ke PATH user-mu:

```powershell
$p = [Environment]::GetEnvironmentVariable("Path", "User"); [Environment]::SetEnvironmentVariable("Path", "$p;$HOME\.local\bin", "User"); $env:Path += ";$HOME\.local\bin"
```

Yang kedua menyimpan API key sebagai environment variable user. Key tidak tampil di layar dan dicek dulu ke
Anthropic:

```powershell
codeboy --set-key
```

Keduanya langsung berlaku di jendela itu dan di semua terminal yang dibuka sesudahnya. Cek instalasinya:

```powershell
codeboy --help
```

Selebihnya sama dengan di macOS dan Linux. Beberapa hal yang berbeda di Windows:

| Hal | Di Windows |
|---|---|
| Terminal | Pakai Windows Terminal, dengan PowerShell, Command Prompt, atau Git Bash. Jendela Git Bash terpisah (mintty) dan terminal lokal MobaXterm tidak didukung karena bukan console Windows; buka Git Bash di dalam Windows Terminal. |
| Command yang dijalankan Claude | Lewat Git Bash kalau Git for Windows terpasang. Tanpa Git, lewat PowerShell: baris aktivitasnya `● PowerShell(…)`, dan aturan izinnya tersimpan sebagai `PowerShell(…)`. Saat mulai, ada catatan `Command dijalankan lewat PowerShell`. |
| `!command` | Dijalankan di PowerShell (`pwsh` kalau ada, kalau tidak Windows PowerShell bawaan). |
| Baris baru | Alt+Enter dipakai Windows Terminal untuk layar penuh. Akhiri baris dengan `\` lalu Enter. |
| Folder proyek | `codeboy C:\proyek\app`, atau `codeboy .` dari dalam foldernya. |
| Tidur | Selama CodeBoy berjalan, Windows dicegah sleep (layar tetap boleh mati), seperti di macOS (bagian 8.3). |

### 3.6 Memilih bahasa tampilan

Tampilan CodeBoy berbahasa Inggris secara bawaan. Semua teks di terminal dan GUI tersedia juga dalam
bahasa Indonesia; tutorial ini memakai tampilan bahasa Indonesia. Cara memilihnya:

| Cara | Contoh | Berlaku |
|---|---|---|
| Di dalam sesi | `/language id` atau `/bahasa id` (kembali: `/language en`) | langsung, dan diingat untuk tempat kamu mengetiknya: terminal atau GUI |
| GUI | menu **Language / Bahasa** di panel pengaturan bawah (tombol model dan mode) | semua tab percakapan sekaligus, diingat untuk GUI |
| Opsi baris perintah | `codeboy --lang id` | hanya untuk jalan itu |
| Environment variable | `export CCMINI_LANG=id` | selama variabel itu ada |
| Installer | `CCMINI_LANG=id` di depan perintah installer (bagian 3.0) | pesan installer + disimpan sebagai pilihan untuk terminal dan GUI |

**Terminal dan GUI mengingat bahasanya masing-masing**, jadi terminal bisa tetap berbahasa Inggris sementara GUI berbahasa
Indonesia. Sampai versi 2.0.0 keduanya memakai satu pilihan yang sama; setelah update, pilihan lamamu tetap berlaku di GUI, dan
terminal mulai dalam bahasa Inggris sampai kamu mengetik `/language id` sekali di sana.

`/language` tanpa argumen menampilkan kedua bahasa untuk dipilih. Nama yang diterima: `en`, `english`, `inggris`, `id`,
`indonesia`, `indonesian`, `bahasa`. Pilihan disimpan di `~/.config/claude-code-mini/config.json`: `{"language": "id"}` untuk GUI,
`{"terminal_language": "id"}` untuk terminal
(Windows: `%USERPROFILE%\.config\claude-code-mini\config.json`). Urutan yang menang:
`--lang`, lalu `CCMINI_LANG`, lalu `config.json`, lalu bahasa Inggris.

Bahasa tampilan tidak mengubah bahasa Claude: Claude menjawab dalam bahasa yang kamu pakai saat mengetik.

### 3.7 Aplikasi desktop: ikon yang tinggal diklik

Installer (dan setiap `--setup`) juga memasang ikon aplikasi **CodeBoy**, jadi CodeBoy bisa dibuka
tanpa mengetik perintah:

| Sistem | Letak ikonnya | Saat diklik |
|---|---|---|
| macOS | `~/Applications/CodeBoy.app`: Launchpad, Spotlight, bisa ditaruh di Dock | Pilih folder proyek, lalu **Terminal** atau **GUI (browser)**; Terminal terbuka dengan CodeBoy sudah jalan. Folder juga bisa diseret ke ikonnya |
| Linux (GNOME, KDE, …) | Menu aplikasi (`~/.local/share/applications/codeboy.desktop`) | Jendela pilih folder (zenity / kdialog), lalu CodeBoy di terminal. Klik kanan ikonnya untuk **Buka di browser (GUI)** |
| Windows | Start Menu (**CodeBoy** dan **CodeBoy (GUI)**) dan Desktop | Jendela pilih folder, lalu CodeBoy di jendela terminal |

Folder terakhir diingat untuk berikutnya. Kalau API key belum tersimpan, aplikasinya langsung menanyakan key (tidak
tampil di layar, seperti `--set-key`) lalu lanjut. Kalau ada error, jendelanya tidak langsung tertutup: tekan Enter
setelah membaca pesannya.

Ikon itu menjalankan `codeboy --app`, yang bisa juga diketik sendiri: `--app` tanpa folder membuka jendela
pilih folder, `--app ~/proyek/aplikasiku` langsung mulai di sana. Di Linux ikon hanya dipasang kalau ada desktop
(bukan server lewat SSH). Lewati dengan `CCMINI_NO_APP=1`, hapus dengan `codeboy --remove-app` (perintahnya
tetap ada). `codeboy --doctor` menampilkan apakah ikonnya terpasang.

Pertama kali di macOS, sistem bertanya apakah **CodeBoy** boleh mengendalikan **Terminal**: klik **OK**,
karena dengan itulah aplikasinya membuka Terminal.

### 3.8 Aplikasi dengan jendela sendiri

Kalau tidak mau memakai terminal sama sekali, unduh aplikasinya, tidak perlu menjalankan installer di atas. Isinya GUI dari
[bagian 4.1](#41-atau-pakai-gui-di-browser) di jendelanya sendiri, dengan ikon sendiri.

| Komputermu | File | Cara memasang |
|---|---|---|
| Windows 10 atau 11 (64-bit) | [codeboy-windows.exe](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-windows.exe) | Klik dua kali. Dipasang hanya untuk akunmu, tanpa hak admin, lalu terbuka sendiri |
| Mac dengan Apple silicon (M1 atau lebih baru) | [codeboy-mac-arm64.dmg](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-mac-arm64.dmg) | Buka file-nya, seret **CodeBoy** ke **Applications**, lalu buka dari sana |
| Mac dengan Intel | [codeboy-mac-x64.dmg](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-mac-x64.dmg) | Sama |
| Ubuntu, Debian (64-bit) | [codeboy-ubuntu.deb](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-ubuntu.deb) | `sudo apt install ./codeboy-ubuntu.deb`, lalu buka dari menu aplikasi |
| Linux lain (64-bit) | [codeboy-linux.AppImage](https://github.com/imransetiadi/claude-code-mini/releases/latest/download/codeboy-linux.AppImage) | `chmod +x codeboy-linux.AppImage`, lalu klik dua kali. Aplikasinya masuk sendiri ke menu aplikasi |

**Sistemmu akan memberi peringatan.** Aplikasinya tidak ditandatangani dengan sertifikat berbayar, jadi sistem tidak mengenal
pembuatnya:

- **Windows** menampilkan "Windows protected your PC" ("Windows melindungi PC Anda"): klik **More info** ("Info selengkapnya"),
  lalu **Run anyway** ("Tetap jalankan"). Kalau **Smart App Control** aktif (di sebagian komputer Windows 11 baru), aplikasi
  tanpa tanda tangan diblokir tanpa pilihan itu; di sana pakai installer di
  [bagian 3.0](#30-cara-tercepat-installer-sekali-jalan).
- **macOS** mengatakan aplikasinya tidak bisa diperiksa: klik **Done**, lalu **Open Anyway** di **System Settings > Privacy &
  Security**. Ini hanya sekali.

Untuk memeriksa sendiri hasil unduhanmu, bandingkan SHA-256-nya dengan `SHA256SUMS` di
[rilisnya](https://github.com/imransetiadi/claude-code-mini/releases/latest).

**Pembukaan pertama** butuh beberapa menit: mesin Claude dan library lain (sekitar 160 MB) diunduh dari Python Package Index,
karena mesin itu milik Anthropic dan lisensinya tidak mengizinkan orang lain membagikannya. Butuh sekitar 1 GB ruang disk. Setelah itu aplikasi meminta
API key, yang langsung dicek ke Anthropic, dan folder proyek. Berikutnya proyek terakhirmu langsung terbuka.

**Di jendelanya**, klik kanan bisa menyalin dan menempel, menyalin gambar, serta membuka atau menyalin link. Ctrl+F (⌘F di Mac)
mencari kata di percakapan, dan Ctrl dengan + atau - memperbesar atau memperkecil semuanya. Kalau halamannya tidak merespons,
aplikasi menawarkan memuatnya ulang; Claude tetap bekerja sementara itu.

**Ini CodeBoy yang sama.** Aplikasinya juga memasang perintah `codeboy`, di tempat yang sama dengan installer.
Sudah punya? Setelan, API key, dan percakapanmu langsung dipakai, dan ikon dari bagian 3.7 digantikan yang ini. Terminal dan
aplikasi bisa dipakai berdampingan.

Yang ditambahkan jendelanya:

- **⋯ > Aplikasi ini**: versi yang terpasang, ganti API key, kembali ke versi sebelumnya, dan log;
- **Ganti proyek** punya tombol **Pilih folder…**; folder yang dijatuhkan ke ikon aplikasi, atau disebut di command line, juga
  terbuka;
- menutup jendela menghentikan semuanya. Kalau Claude masih bekerja, kamu ditanya dulu;
- tidak ada input suara: tombol mikrofonnya memberi tahu cara sistemmu mengetik ucapan (Windows: **Windows+H**, Mac: tombol
  dikte).

**Update** lewat tombol di halaman, seperti di [bagian 17](#17-update-dan-uninstall), begitu juga kembali ke versi lama. Program di
sekelilingnya (jendela, dan Python yang ikut di dalamnya) lebih jarang berubah; kalau berubah, aplikasinya menawarkan untuk
mengunduh installer baru, memeriksa SHA-256-nya, lalu membukanya.

**Uninstall.** Windows: **Settings > Apps**. Kamu ditanya apakah mesin dan library-nya (sekitar 700 MB) ikut dihapus. Mac: pindahkan
aplikasinya ke Trash. Ubuntu: `sudo apt remove codeboy`. AppImage: hapus file-nya. Di Mac dan Linux, mesin dan library
tetap ada di `~/.local/share/claude-code-mini`; cara menghapusnya ada di bagian 17. Setelan, API key, dan percakapanmu tidak
pernah ikut terhapus.

## 4. Sesi pertama

Masuk ke folder proyek, lalu jalankan:

```bash
cd ~/proyek/kalkulator
CodeBoy
```

Bisa juga `codeboy ~/proyek/kalkulator` dari folder mana saja. Folder itu menjadi wilayah kerja Claude:
isinya bebas dibaca, sedangkan akses ke luar folder ditanyakan dulu. Tanpa `--model`, modelnya Opus; gambar di bawah
memakai `--model sonnet`, yang lebih murah.

Gambarnya dari sesi nyata di proyek Python kecil yang punya bug: fungsi `divide` di `calculator.py` malah mengalikan, dan
`test_calculator.py` mengetesnya. Tampilannya di sini berbahasa Inggris; setelah `/language id`, semuanya berbahasa
Indonesia. Tulis saja maumu dengan kata-kata biasa, dalam bahasa apa pun; Claude menjawab dalam bahasa yang kamu pakai.

<img src="images/terminal-permission.svg" width="100%" alt="CodeBoy di terminal: banner pembuka, pesan 'run the tests with python3 -m unittest -v, then fix anything that fails', baris Connected, dan panel izin 'Claude needs your permission' untuk sebuah command Bash dengan pilihan 1, 2, dan 3.">

1. **Banner** menampilkan folder proyek (📂), model dan mode izin (🤖), serta shortcut-nya.
2. **`›` adalah pesanmu**, dan `✓ Connected` (`✓ Terhubung`) memastikan model, mode, dan bahwa API key-mu yang dipakai.
3. **`🔐 Claude needs your permission`** (`Claude minta izin`) muncul sebelum Claude menjalankan command. Pindahkan tanda
   `❯` dengan ↑/↓ lalu Enter, atau ketik nomornya. `2` berarti "ya, dan jangan tanya lagi untuk command ini"; aturannya
   disimpan di `.claude/settings.local.json`.

<img src="images/terminal-result.svg" width="100%" alt="Lanjutan giliran itu: aturan ditambahkan, test dijalankan dan test_divide gagal, Claude mencari def divide, sebuah Update dengan diff bernomor baris mengganti 'return a * b' dengan 'return a / b', test lulus, Claude menjelaskan perbaikannya, baris Done menampilkan 5 langkah, 15,3 detik, 454 token dan $0.0297, disusul baris '1 file changed', dan toolbar menampilkan mode, model, konteks, biaya, dan branch git.">

4. **Output tiap command** muncul di bawahnya, setelah `⎿`. Di sini `test_divide` gagal.
5. **Edit tampil sebagai diff.** Mode awalnya `acceptEdits`, jadi edit di dalam proyek langsung diterapkan. Semua
   perubahannya tetap kamu lihat, dan `/rewind` mengembalikannya.
6. **Claude memeriksa hasilnya**: test dijalankan lagi, kali ini tanpa bertanya, dan lulus.
7. **`✓ Done`** (`✓ Selesai`) merangkum giliran itu: jumlah langkah, durasi, token, biaya giliran, dan biaya sesi. Baris
   `📝` di bawahnya menyebut file yang berubah (bagian 20).

Untuk keluar, tekan **Ctrl+D**, ketik `/exit`, atau tekan **Ctrl+C dua kali**. CodeBoy lalu menampilkan
total biaya dan perintah untuk melanjutkan percakapan ini nanti:

```text
Total biaya: $0.0410 · Lanjutkan nanti dengan:
  codeboy /home/dev/proyek/kalkulator --resume 93d57805-c135-45ea-88ae-2744df32bf27
```

### 4.1 Atau pakai GUI di browser

Kalau lebih suka jendela daripada terminal, jalankan dengan `--gui`:

```bash
codeboy ~/proyek/kalkulator --gui
```

CodeBoy menyalakan server kecil di komputermu sendiri (`127.0.0.1`), lalu membuka tampilannya di browser.
Kalau ada Edge atau Chrome, tampilannya dibuka sebagai jendela aplikasi tanpa address bar; kalau tidak, di browser
bawaan. Terminalnya tetap terbuka dan menampilkan alamatnya:

```text
>_ CodeBoy GUI · 📂 /home/dev/proyek/kalkulator
  http://127.0.0.1:8765/?t=…
  Browser sudah dibuka. Biarkan terminal ini terbuka; Ctrl+C (atau /exit di GUI) untuk berhenti.
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/gui-permission-dark.png">
  <img src="images/gui-permission.png" width="100%" alt="GUI saat minta izin: bar atas dengan folder proyek dan branch git, riwayat obrolan di kiri, langkah-langkah Claude dengan perubahan test_calculator.py yang berwarna, baris langkah 'Running python3 -m unittest -v' dan di bawahnya kartu 'Claude needs your permission' dengan tiga tombol bernomor, rencana Claude ('1 of 2, Running all tests') dan baris status dengan tombol Stop di atas kolom pesan, serta model, mode, dan biaya di bawah.">
</picture>

Isinya sama dengan versi terminal, hanya tampilannya berbeda:

- **Tema.** Tema bawaan "neon luar angkasa": latar biru-hitam berbintang dengan nebula samar, aksen biru neon yang
  berpendar di tombol utama, kolom ketik yang sedang dipakai, dan pilihan aktif (huruf Geist, ikon Phosphor); ada juga
  varian terang yang datar. Bintangnya bergerak sangat pelan dan diam kalau sistem diatur "kurangi gerakan".
  Tombol bulan/matahari di bar atas membuka menu tema: **Neon luar angkasa** (bawaan), **Tengah malam** (hitam datar,
  tanpa pendar dan tanpa gerakan), **Synthwave** (ungu dengan neon merah muda), **Aurora** (hijau toska gelap dengan
  neon hijau), **Kontras tinggi** (hitam, putih, dan kuning, dengan garis fokus lebih tebal), **Terang**, **Kertas**
  (krem hangat), dan **Ikuti sistem**, yang mengikuti setelan terang/gelap komputermu dengan tema terang dan tema
  gelap yang terakhir kamu pilih. ↑ dan ↓ berpindah di menu, Enter mencoba tema, Esc menutup; pilihannya diingat.
- **Halaman awal.** Percakapan baru dibuka dengan tiga percakapan terakhir di proyek ini (**Lanjutkan percakapan**; klik
  untuk meneruskan) dan perubahan yang belum di-commit, dengan tombol **Lihat perubahan** dan **Commit**. Di bawahnya
  empat saran pembuka (jelaskan proyek, cari bug, tulis test, ringkas perubahan); teksnya masuk ke kolom pesan dan bisa
  kamu ubah dulu.
- **Percakapan.** Pesanmu tampil sebagai gelembung, jawaban Claude dirender sebagai markdown (judul, daftar, tabel,
  blok kode dengan warna sintaks) dan mengalir sedikit demi sedikit selagi Claude menulisnya. Kalau layar sedang digulir
  ke atas, tombol panah di kanan bawah membawa ke pesan terbaru.
- **Lompat antar pertanyaan.** Saat jawaban panjang digulir, pertanyaanmu menempel di atas sebagai satu baris. Klik
  barisnya untuk kembali ke pertanyaan itu; panahnya, atau Alt+↑ dan Alt+↓, pindah ke pertanyaan sebelum dan sesudahnya.
- **Langkah Claude.** Setiap langkah tampil sebagai satu baris dengan bahasa biasa: `Membaca harga.py 24 baris`,
  `Mengedit kupon.py +2 −1`, `Menjalankan python3 -m unittest OK`. Selama Claude bekerja, barisnya bertambah satu per
  satu, dan edit menampilkan diff-nya (warna sintaks, nomor baris, kata yang berubah ditandai). Setelah itu semuanya
  melipat jadi satu kalimat, misalnya `Membaca 3 file, mengedit 2 file`; klik untuk membukanya lagi. Klik satu baris
  untuk output atau diff-nya, dan klik baris `Membaca` untuk membuka file itu. Langkah yang gagal tetap terlihat.
- **Rencana Claude.** Untuk pekerjaan dengan tiga bagian atau lebih, Claude membuat daftar tugas sendiri dan
  mencentangnya satu per satu. Daftarnya tampil di atas kolom pesan: `2 dari 4`, garis progres, dan bagian yang sedang
  dikerjakan. Klik untuk melihat semuanya. Rencana yang selesai hilang saat kamu mengirim pesan berikutnya. Pertanyaan dan
  perubahan kecil tetap tanpa rencana; tulis "buat rencana dulu, lalu kerjakan" kalau kamu tetap mau.
- **Izin dan persetujuan rencana.** Pertanyaan izin (bagian 6) muncul tepat di bawah langkah yang memintanya, dengan
  command atau perubahannya; persetujuan rencana muncul dengan cara yang sama. Setelah dijawab, kartunya menyusut jadi satu baris. Klik
  tombolnya atau tekan 1/2/3. Pilihan "Tidak" membuka kolom untuk memberi tahu Claude harus bagaimana. Judul tab
  berubah menjadi 🔐 selama ada pertanyaan yang menunggu.
- **Saat Claude bekerja.** Di atas kolom pesan tertulis apa yang sedang dikerjakan (`Menjalankan python3 -m unittest`),
  berapa lama, dan tombol **■ Stop**. Kolom pesan tetap bisa dipakai, dengan aturan yang sama seperti bagian 7.4: pesan biasa dibaca Claude
  setelah langkah yang sedang jalan, `/perintah` dan `!command` antre, dan antreannya tampil di atas kolom pesan.
- **Tombol di bawah jawaban.** **Salin**, **Dengar** (dibacakan dengan suara browser; `/speak on` membacakan semua
  jawaban), dan **Ulangi** di bawah jawaban terakhir, yang mengirim ulang permintaan terakhirmu. Tiap blok kode punya
  tombol salin di pojoknya, dan baris command menampilkannya saat kursor diarahkan ke baris itu. Kode yang
  disalin tanpa Enter di akhir, jadi tidak langsung jalan saat ditempel di terminal.
- **File yang berubah di giliran itu.** Muncul sebagai kartu, misalnya `1 file berubah +3 −0 test_calculator.py`, dengan
  tombol **Lihat perubahan** (panel **Perubahan**, bagian 20) dan **Commit**.
- **Sidebar riwayat obrolan.** Di kiri: percakapan di folder proyek ini, satu baris per percakapan, terbaru di atas dan
  dikelompokkan per hari, yang sedang dibuka ditandai. Klik salah satunya untuk melanjutkan, **+ Baru** untuk percakapan baru. Setiap pindah, layar jadi
  lembar baru: percakapan baru mulai kosong, dan percakapan yang dilanjutkan menampilkan pesan, jawaban, dan
  langkah miliknya sendiri dari awal, di bawah judulnya. Reload halaman hanya menampilkan percakapan yang sedang dibuka.
  Yang tampil 60 percakapan terbaru; gulir ke bawah, atau klik **Tampilkan percakapan lama**, untuk sisanya. Kotak
  `Cari percakapan…` menemukan semuanya menurut judul dan, mulai tiga huruf, menurut isi pesannya (bagian 22). Arahkan kursor ke salah satu percakapan (di layar
  sentuh: ketuk **⋯** di barisnya) untuk memunculkan bintang (sematkan di atas), ✎ (ganti nama; Enter simpan, Esc batal) dan 🗑 (hapus permanen, setelah konfirmasi; percakapan yang
  sedang dibuka tidak bisa dihapus). Untuk menyembunyikan sidebar: tombol panel di kiri atas, tombol ‹ di sebelah **+ Baru**, atau Ctrl+B (⌘B di Mac);
  pilihannya diingat. Di jendela sempit, sidebar menggeser masuk menutupi halaman.
- **Teks yang belum dikirim** tetap menempel di percakapannya: masih ada setelah kamu pindah percakapan, me-reload halaman,
  atau menutup browser.
- **Lampiran.** Klik 📎 di kiri kolom pesan, seret file ke halaman, atau tempel gambar/screenshot dengan Ctrl+V
  (di mana pun kursor berada, tidak harus di kolom pesan). Tiap file tampil sebagai chip di atas kolom pesan (×
  untuk membatalkan), gambar dengan thumbnail-nya. Saat dikirim, file disimpan di
  `~/.local/share/claude-code-mini/uploads/` (maks. 25 MB per file, dihapus otomatis setelah 14 hari) dan Claude
  membacanya dengan tool `Read`, yang bisa membaca gambar, PDF, dan teks. Gelembung pesanmu menampilkan gambarnya;
  klik untuk memperbesar. (Untuk file yang sudah ada di folder proyek, `@path` tetap lebih praktis, bagian 7.2.)
- **Notifikasi.** Tombol 🔔 di bar bawah menyalakan bunyi lembut plus notifikasi browser (`✓ Claude selesai`,
  `🔐 Claude minta izin`) saat Claude selesai atau minta izin sementara kamu sedang di tab atau jendela lain.
  Browser meminta izin notifikasi saat pertama kali kamu mengirim pesan; klik 🔔 lagi untuk mematikannya.
- **Claude bertanya.** Kalau Claude butuh keputusanmu, pertanyaannya tampil sebagai kartu: klik pilihannya (atau
  tekan nomornya), centang beberapa kalau tertulis `boleh pilih lebih dari satu`, atau ketik jawaban sendiri di
  kolom `Lainnya`, lalu klik **Kirim jawaban**. Satu pertanyaan dengan satu pilihan langsung terkirim saat diklik.
  **Biarkan Claude memutuskan** menyerahkan pilihannya ke Claude (bagian 6.7).
- **Versi baru.** Kalau ada versi baru di GitHub, strip di atas halaman memberi tahu, dengan tombol untuk menyalin
  perintah `codeboy --update` (bagian 17).
- **Bawah.** Satu tombol ringkasan model & mode izin (mis. `Sonnet 5.6 · auto-terima edit`); klik untuk mengganti
  mode izin, model, dan effort (bagian 10). Di sebelahnya pemakaian konteks, biaya, goal, dan tugas background.
- **Atas.** Tombol sidebar (tampilkan/sembunyikan riwayat), folder proyek, branch git (`main · 3 berubah`), tombol
  tema, dan menu **⋯** berisi **Percakapan baru** (`/clear`), **Rewind**, **Cari di percakapan ini**, **Bantuan**, dan
  **Keluar**.
- **Cari di percakapan ini.** **⋯ > Cari di percakapan ini** menandai semua tempat yang memuat kata-katamu dan melompat dari satu
  ke berikutnya dengan Enter (Shift+Enter untuk mundur). Di aplikasi dengan jendela sendiri, Ctrl+F juga membukanya; di
  browser, Ctrl+F adalah pencarian milik browser.
- **Bantuan.** **⋯ > Bantuan** atau `/help` membuka jendela berisi semua tombol dan perintah, dengan kotak cari. Klik sebuah
  perintah untuk memasukkannya ke kotak pesan.
- **`!command`.** Command yang dijalankan dengan `!` terlihat sedang berjalan di atas kolom pesan dan bisa
  dihentikan dengan **■ Stop** atau Esc.

| Tombol keyboard | Fungsi |
|---|---|
| Enter / Shift+Enter | kirim / baris baru |
| Esc | hentikan Claude (sama dengan tombol Stop) |
| Shift+Tab | ganti mode izin |
| Tab | pilih saran `/perintah` atau `@path` yang muncul saat mengetik |
| ↑ (kolom kosong) | pesan yang terakhir dikirim |
| Alt+↑ / Alt+↓ | lompat ke pertanyaanmu sebelumnya / berikutnya di percakapan itu |
| Ctrl+B (⌘B di Mac) | tampilkan / sembunyikan sidebar riwayat |
| Ctrl+K (⌘K di Mac) | buka palet perintah (bagian 22) |
| Ctrl+Shift+G (⌘⇧G di Mac) | tampilkan / sembunyikan panel **Perubahan** (bagian 20) |
| Ctrl+V (ada gambar/file di clipboard) | lampirkan, di mana pun kursor berada |
| Ctrl+Shift+V | tempel teks panjang sebagai teks; kalau tidak, tempelan 32 KB ke atas menjadi lampiran `.txt` |
| 1 / 2 / 3, atau ↑ / ↓ lalu Enter | jawab pertanyaan izin yang sedang tampil, atau pilih opsi di kartu pertanyaan Claude |

Semua perintah dan shortcut lain (`!command`, `@file`, `# catatan`, `/goal`, `/tasks`, `/model`, …) diketik di
kolom pesan, sama seperti di terminal. Percakapan dari GUI dan terminal tersimpan di tempat yang sama, jadi bisa
dilanjutkan dari mana saja (`--resume`, `-c`, atau sidebar riwayat).

<img src="images/gui-themes.png" width="100%" alt="Enam gambar kecil dari kartu izin yang sama, masing-masing dengan tema lain: Neon luar angkasa (biru tua dengan pendar biru), Tengah malam (hampir hitam, datar), Synthwave (ungu dengan neon merah muda), Aurora (toska gelap dengan neon hijau), Kontras tinggi (hitam dengan garis putih dan aksen kuning), dan Kertas (krem dengan teks cokelat).">

Untuk berhenti, pilih **⋯ → Keluar**, ketik `/exit`, atau tekan **Ctrl+C** di terminalnya. Aplikasi langsung tertutup, juga
saat Claude sedang bekerja: command yang sedang ia jalankan dan tugas background-nya ikut berhenti, dan pesan yang belum
dibaca Claude kembali ke kolom pesan. Me-reload atau membuka tab baru tidak memutus apa pun: percakapan yang sedang berjalan
langsung tampil lagi.

> **Keamanan.** Bawaannya, server GUI hanya menerima koneksi dari komputer itu sendiri (lihat bagian 16.2
> untuk HP), dan setiap permintaan harus membawa token acak yang dicetak di terminal (bagian `?t=…` di alamatnya). Halaman web lain yang kamu buka tidak bisa
> mengirim perintah ke Claude lewat GUI ini. Jangan bagikan alamat lengkapnya.

Opsi tambahan: `--port 9000` memakai port lain (bawaan `8765`; kalau terpakai, dipilih port berikutnya), dan
`--no-browser` tidak membuka browser otomatis. Untuk server lewat SSH, lihat bagian 16.1.

## 5. Membaca layar

### 5.1 Baris aktivitas

| Tampilan | Arti |
|---|---|
| `● Read(kalkulator.py)` | Claude membaca file |
| `● Bash(python3 -m unittest -v)` | Claude menjalankan command |
| `● Update(kalkulator.py)` + diff | Claude mengedit file (`-` dihapus, `+` ditambah, lengkap dengan nomor baris) |
| `● Write(…)` | Claude membuat atau menimpa file |
| `● Rencana(1/3 · ☒ …)` | Claude memperbarui rencananya (daftar tugas) |
| `⎿ …` | hasil tool di atasnya; yang panjang dipotong (`… +27 baris`) |
| `●` berwarna ungu dan menjorok | aktivitas sub-agent |

### 5.2 Spinner saat Claude bekerja

Selama Claude bekerja, prompt tetap ada di bawah dan bisa dipakai (bagian 7.4). Output Claude dicetak di atasnya,
dan status kerjanya tampil di toolbar, tepat di bawah prompt:

```text
› ketik pesan susulan… Enter = kirim (dibaca Claude setelah langkah ini) · Esc = hentikan
  ⏵⏵ auto-terima edit (shift+tab)  ·  sonnet-5-6 · konteks 12% · $0.0379
  ─╱╲╱─ Mengulik… Bash (12s · ↓ 1.2k token · esc untuk berhenti)
```

Baris pertama adalah prompt dengan petunjuk redup (hilang begitu kamu mengetik). Baris ketiga adalah spinnernya:
kata kerjanya berganti-ganti (Berpikir, Mengulik, Meracik, Ngoding, …), lalu tool yang sedang berjalan, lama
giliran, token keluaran, dan pengingat bahwa **Esc** menghentikan Claude. Kalau sub-agent sedang bekerja,
progresnya (jumlah tool, token, aktivitas terakhir) ikut ditampilkan. Di mode `-p` (tanpa prompt) spinner yang
sama tampil sebagai baris terakhir di layar.

### 5.3 Toolbar di bawah prompt

```text
  ⏵⏵ auto-terima edit (shift+tab)  ·  sonnet-5-6 · konteks 12% · $0.0379 · ? untuk bantuan
```

Dari kiri: mode izin (ganti dengan Shift+Tab), model, pemakaian konteks, dan total biaya sesi. Kalau ada goal
aktif atau tugas background, muncul tambahan seperti `🎯 goal · 2m 10s · 3 cek (/goal)` dan
`⧗ 1 background (/tasks)`, plus satu baris progres untuk tiap tugas background. Saat Claude bekerja, di bawahnya
ada baris spinner (5.2) dan, kalau ada, pesan yang sedang menunggu (7.4):

```text
  ⏳ dibaca Claude setelah langkah ini: tambahkan juga tes untuk pembagian
  ⏳ setelah giliran selesai: /clear  (↑ di kolom kosong = ambil kembali)
```

Toolbar diperbarui tiap detik saat Claude diam dan beberapa kali per detik saat Claude bekerja, termasuk saat
kamu sedang mengetik.

**Status line buatanmu sendiri.** `/statusline <command>` menambah satu baris di bawah toolbar berisi output
sebuah command (baris pertamanya saja), diperbarui tiap beberapa detik. Command-nya menerima info sesi sebagai JSON
di stdin, formatnya sama dengan `statusLine` Claude Code: `model.id`, `model.display_name`, `cwd`, `session_id`,
`cost.total_cost_usd`, `context_window.used_percentage`, plus `permission_mode` dan `effort`. Contoh dengan `jq`:

```text
› /statusline jq -r '"\(.model.display_name) · $\(.cost.total_cost_usd)"'
✓ Status line diatur: … (tersimpan; tampil di bawah prompt, diperbarui tiap beberapa detik)
```

`/statusline` saja menampilkan yang sedang dipakai (dan error-nya, kalau command-nya gagal); `/statusline off`
mematikannya. Pilihan ini tersimpan untuk sesi berikutnya. Dengan `--user-settings` (bagian 15), `statusLine` di
`~/.claude/settings.json` juga dipakai. `statusLine` di file setelan proyek sengaja **tidak** dipakai, supaya repo
hasil clone orang lain tidak bisa menjalankan command di komputermu. Status line hanya tampil di terminal.

**Mode vim.** `/vim` menyalakan (atau mematikan) tombol ala vim di kolom ketik; pilihan ini tersimpan. Toolbar
menampilkan `-- INSERT --` atau `-- NORMAL --`. Di mode vim, Esc di INSERT berpindah ke NORMAL (tidak menghentikan
Claude); Esc di NORMAL, atau Ctrl+C, menghentikan Claude seperti biasa.

### 5.4 Status akhir giliran

| Baris | Arti |
|---|---|
| `✓ Selesai · 5 langkah · 15.3 detik · ↑ 41.2k · ↓ 454 token · biaya: $0.0297 · total sesi: $0.0297` | giliran selesai normal: langkah, durasi, token yang dibaca (↑) dan ditulis (↓), biaya, total sesi |
| `⏹ Dihentikan oleh user · ketik instruksi baru, atau 'lanjutkan'` | kamu menekan Esc atau Ctrl+C |
| `⏹ Dihentikan oleh user · lanjut ke pesan susulan` | kamu menekan Esc saat ada pesan susulan yang belum dibaca; Claude langsung mengerjakan pesan itu (7.4) |
| `✗ Berhenti: batas budget $5 tercapai.` | batas `--budget` tercapai |
| `✗ Berhenti: Batas $5 untuk hari ini sudah habis …` | batas `/budget` tercapai di tengah giliran (bagian 22) |
| `✗ Berhenti (…)` | giliran berakhir karena error; untuk error API, baris berikutnya (setelah `→`) menyebut yang perlu dilakukan |
| `⚠ API Claude tidak bisa dihubungi · dicoba lagi dalam 12s (6 dari 10)` | koneksi internet putus (atau API-nya sedang penuh, membatasi permintaan, atau error): Claude mencoba lagi sendiri selama beberapa menit; Esc untuk berhenti |
| `🔄 Menyambung ulang (1/3)…` | mesin Claude crash atau koneksi putus, sedang dipulihkan otomatis |

## 6. Izin dan mode izin

### 6.1 Apa saja yang perlu izin?

| Jenis tool | Perlakuan |
|---|---|
| Membaca dan mencari file di folder proyek (`Read`, `Glob`, `Grep`), `WebSearch`, rencana Claude | selalu langsung jalan |
| Membaca file di luar folder proyek (kunci SSH, proyek lain) | ditanya; jawab `2` atau pakai `/add-dir <folder>` untuk mengizinkan satu folder selama sesi ini |
| Membuka halaman web: `WebFetch` | ditanya per situs; jawab `2` untuk mengizinkan situs itu seterusnya |
| Edit file: `Edit`, `Write`, … | langsung diterapkan di mode `acceptEdits` (mode awal); ditanya di mode `default` |
| `Bash` dan tool lain | ditanya, kecuali sudah diizinkan |
| `AskUserQuestion` (Claude bertanya pilihan ganda) | selalu ditanyakan ke kamu (bagian 6.7) |

### 6.2 Panel izin

```text
╭─ 🔐 Claude minta izin ──────────────────╮
│ Bash                                    │
│ python3 -m unittest -v 2>&1 | tail -40  │
╰─────────────────────────────────────────╯
❯ 1 Ya
  2 Ya, dan jangan tanya lagi untuk Bash(python3 -m unittest -v) (disimpan di .claude/settings.local.json)
  3 Tidak, dan beri tahu Claude harus bagaimana
Pilih [1/2/3, Enter=1] ›   (↑↓ pilih · Enter kirim · atau ketik)
```

| Jawaban | Efek |
|---|---|
| `1` atau Enter (atau ↑↓ ke pilihan lalu Enter) | izinkan sekali ini |
| `2` | izinkan, lalu simpan aturan yang disarankan Claude Code ke `.claude/settings.local.json` proyek (berlaku seterusnya di proyek itu). Kalau tidak ada saran aturan, izin berlaku untuk tool tersebut sampai CodeBoy ditutup. |
| `3` | tolak, lalu (opsional) ketik instruksi untuk Claude, mis. "pakai pytest -q saja" |
| Ctrl+C | batalkan: permintaan ditolak dan giliran dihentikan |

Hati-hati: Enter tanpa angka berarti **Ya**.

Kalau permintaan datang dari sub-agent atau agent background, judul panelnya menyebut agent tersebut, misalnya
`Agent #2 “cari pemakaian fungsi X” (background) · Claude minta izin`.

### 6.3 Mode izin

| Mode | Label di toolbar | Perilaku |
|---|---|---|
| `default` | `? tanya dulu sebelum edit & command` | edit file dan command ditanya |
| `acceptEdits` (**mode awal**) | `⏵⏵ auto-terima edit` | edit file langsung diterapkan; command tetap ditanya |
| `plan` | `⏸ plan mode` | Claude hanya menyelidiki dan menyusun rencana, tanpa mengubah apa pun sampai rencananya kamu setujui |
| `bypassPermissions` (`--yolo`) | `⚠ YOLO: tanpa izin` | semua tool jalan tanpa bertanya |
| `dontAsk` | `dontAsk` | tidak pernah bertanya: yang belum diizinkan langsung ditolak |
| `auto` | `⏵ auto mode` | keputusan izin diserahkan ke pemeriksa otomatis Claude Code (fitur baru; tergantung versi Claude Code) |

Cara mengganti mode:

- **Shift+Tab** di prompt: berputar `default → acceptEdits → plan → default`. Teks yang sedang diketik tidak hilang.
- `/mode <nama>`, misalnya `/mode plan`. `/mode` tanpa nama menampilkan daftar mode untuk dipilih (↑/↓ lalu Enter).
- Saat start: `--mode plan`, atau `--yolo` (sama dengan `--mode bypassPermissions`).

Mode yang terakhir kamu pilih lewat Shift+Tab, `/mode`, atau GUI dipakai lagi saat start berikutnya, tetapi yang diingat
hanya `default`, `acceptEdits`, dan `auto`. `-p` dan `--queue` selalu mulai di `acceptEdits` kecuali kamu memberi `--mode`.

### 6.4 Plan mode

Plan mode cocok untuk perubahan besar: Claude menyelidiki dulu, lalu menyodorkan rencana untuk kamu setujui.

```text
╭─ 📋 Rencana dari Claude ───────────────╮
│ 1. Tambah fungsi ekspor_csv() …        │
│ 2. …                                   │
╰────────────────────────────────────────╯
  1 Ya, mulai dan auto-terima edit
  2 Ya, tapi tanya dulu setiap edit
  3 Tidak, lanjut merencanakan
Setujui rencana? [1/2/3, Enter=1] ›
```

`1` menjalankan rencana dalam mode `acceptEdits`, `2` dalam mode `default`. `3` memintamu menulis apa yang perlu
diubah, lalu Claude merevisi rencananya.

Contoh: `codeboy ~/proyek --mode plan`, lalu ketik `rancang fitur ekspor laporan ke CSV`.

### 6.5 Mode YOLO

`--yolo` membuat semua tool jalan tanpa bertanya, termasuk `rm`, `git push`, dan sejenisnya. Hanya command yang ditangkap
penjaga yang tetap menunggu persetujuanmu (bagian 6.8). Pakai hanya di container/VM sekali pakai, atau di repo yang aman
di-reset.

Claude Code menolak mode YOLO kalau dijalankan sebagai root/sudo. Jalankan sebagai user biasa. Khusus untuk
container/VM sekali pakai, ada jalan pintas: `IS_SANDBOX=1 codeboy . --yolo`.

### 6.6 Melihat dan mencabut izin

- `/allow` menampilkan tool yang otomatis diizinkan, izin sesi, dan aturan yang tersimpan di `.claude/settings*.json`.
- `/allow reset` menghapus izin sesi (file aturan tidak diubah).
- `/permissions` menampilkan aturan izin yang tersimpan, bernomor, lengkap dengan file asalnya. `/permissions hapus 2`
  mencabut aturan nomor 2 dari filenya; Claude akan ditanya lagi mulai pesan berikutnya.

```text
› /permissions
Aturan izin tersimpan di proyek ini:
   1. Bash(npm test)  boleh tanpa tanya · .claude/settings.local.json (hanya di komputer ini)
   2. WebFetch(domain:docs.python.org)  boleh tanpa tanya · .claude/settings.json (ikut di git, …)
Cabut satu aturan: /permissions hapus <nomor>
```

- `/add-dir ../lib-bersama` memberi Claude izin bekerja di folder lain juga, sampai CodeBoy ditutup. Di mode
  `acceptEdits`, edit di folder itu langsung diterapkan, sama seperti di folder proyek.

### 6.7 Claude bertanya (pilihan ganda)

Kadang Claude butuh keputusan yang hanya bisa kamu ambil, misalnya database mana yang dipakai. Claude lalu bertanya
dengan pilihan bernomor:

```text
● Pertanyaan(Pakai database apa?)
╭─ ❓ Claude bertanya · Database ─────────────────────────────────╮
│ Pakai database apa?                                             │
╰─────────────────────────────────────────────────────────────────╯
  1. Postgres  cocok untuk banyak user
❯ 2. SQLite  satu file, tanpa server
  3. Lainnya  ketik jawabanmu sendiri
Jawab [1-3, Enter=1, atau langsung ketik jawabanmu] › 2
  → SQLite
```

- Pindahkan tanda `❯` dengan ↑/↓ lalu Enter, atau ketik nomornya lalu Enter (Enter saja = pilihan 1).
- Kalau tertulis `boleh beberapa`, Spasi mencentang pilihan (`[x]`) dan Enter mengirim; atau ketik beberapa nomor sekaligus, misalnya `1,3`.
- Mau jawaban lain? Langsung ketik jawabanmu (atau pilih `Lainnya`).
- Ctrl+C membatalkan pertanyaan dan menghentikan Claude.
- Di mode `-p` tanpa terminal, tidak ada yang bisa menjawab: Claude diminta memilih sendiri dan menyebutkan
  asumsinya.

Di GUI, pertanyaannya tampil sebagai kartu dengan tombol (bagian 4.1).

### 6.8 Penjaga command berbahaya

Ada command yang merusak pekerjaan dan tidak bisa dibatalkan. CodeBoy menampilkannya di kartu merah dan menunggu
persetujuanmu, di semua mode izin, termasuk `auto` dan `--yolo`, juga kalau aturan yang tersimpan sebenarnya
mengizinkannya:

- **Di komputer ini:** `rm -rf ~`, `mkfs`, `curl … | sh`, dan sejenisnya.
- **Di git:** `git reset --hard`, `git push --force`, `git clean -f`, …
- **Di cloud dan cluster:** `terraform destroy`, `kubectl delete namespace`, `helm uninstall`, serta menghapus bucket,
  database, atau seluruh proyek lewat `aws`, `gcloud`, `az`, dan alat serupa.
- **Di database:** `DROP TABLE`, `prisma migrate reset`, `redis-cli flushall`, …

Kalau tidak ada yang bisa ditanya (`-p` di dalam script), command itu diblokir dan Claude diberi tahu alasannya. Penjaga
ini berupa daftar, bukan sandbox: ia tidak mengenal semua cara untuk merusak sesuatu.

**Daftar milik proyekmu.** Tambahkan command yang ingin ditanyakan dulu oleh timmu di `.codeboy.json` di folder
proyek. `*` berarti apa saja, dan `why` melanjutkan kalimat "Command ini …":

```json
{ "guard": [ "./deploy.sh prod", { "command": "npm run release*", "why": "menerbitkan paketnya untuk semua orang" } ] }
```

Daftar ini hanya bisa menambah command yang ditanyakan, jadi sebuah repo tidak bisa memakainya untuk mematikan penjaga.
`/guard` menampilkan statusnya dan daftar milik proyek. `/guard off` mematikan penjaga dan diingat; `--no-guard` atau
`CCMINI_GUARD=off` hanya untuk satu kali jalan.

## 7. Cara mengetik pesan

| Ketik | Fungsi |
|---|---|
| Enter | kirim pesan |
| `\` di akhir baris lalu Enter, atau Alt+Enter | baris baru (pesan multi-baris) |
| ↑ / ↓ | riwayat pesan (tersimpan di `~/.claude-code-mini_history`) |
| `/` | buka menu perintah; Tab memilih salah satunya (lihat di bawah) |
| Tab | lengkapi `/perintah` dan `@path` |
| Ctrl+V (Windows Terminal: Alt+V) | tempel gambar dari clipboard sebagai lampiran (bagian 7.2) |
| `?` | sama dengan `/help` |
| `!command` | jalankan command shell langsung |
| `@path` | lampirkan file atau folder |
| `# catatan` | simpan catatan ke `CLAUDE.md` |

Teks multi-baris yang di-paste otomatis jadi satu pesan. Di Terminal macOS, Alt (Option)+Enter baru berfungsi
setelah opsi "Use Option as Meta key" diaktifkan (di iTerm2: Option key → Esc+). Kalau tidak, pakai `\` lalu
Enter. Di Windows Terminal, Alt+Enter dipakai untuk layar penuh, jadi pakai `\` lalu Enter.

**Menu "/"** dikelompokkan menurut keperluan: percakapan, perubahan dan Git, model, biaya, dan seterusnya. Perintah yang
paling sering kamu pakai ada di atas. Ketik beberapa huruf untuk menyaringnya: yang namanya diawali huruf itu muncul dulu,
lalu yang memuatnya. `/new` sama dengan `/clear`.

### 7.1 `!command`: jalankan command sendiri

```text
› !git status --short
! git status --short
  ⎿ M kalkulator.py
  (output akan ikut dikirim ke Claude bersama pesan berikutnya)
› rangkum perubahan ini dan usulkan pesan commit
```

- Dijalankan di folder proyek memakai shell-mu (`$SHELL`; di Windows: PowerShell), dengan batas waktu 10 menit.
- Layar menampilkan maksimal 30 baris output; yang dikirim ke Claude maksimal 30.000 karakter terakhir.
- Tidak perlu izin, karena kamu sendiri yang mengetiknya.

### 7.2 `@path`: lampirkan file atau folder

```text
› jelaskan alur fungsi utama di @src/app.py dan @src/utils/
  ⎿ Melampirkan @src/app.py (120 baris)
  ⎿ Melampirkan isi folder @src/utils/ (5 item)
```

- Isi file ikut dilampirkan (maksimal 200 KB; sisanya dipotong). File biner dilewati.
- Gambar dan PDF (`@desain.png`, `@laporan.pdf`) diserahkan ke Claude sebagai lampiran: Claude membacanya sendiri
  dengan tool `Read`.
- Untuk folder, yang dilampirkan adalah daftar isinya (tanpa `.git`, `node_modules`, `__pycache__`).
- Tab melengkapi path. Untuk path berspasi, tulis `\ `, misalnya `@laporan\ akhir.md`.

#### Menempel gambar: Ctrl+V atau seret file

```text
📎 [Gambar #1] ditempel dari clipboard (182 KB) · hapus teksnya dari pesan untuk membatalkan
› [Gambar #1] kenapa tampilan halaman ini berantakan?
  ⎿ Melampirkan tempel-104512.png
```

- Ambil screenshot ke clipboard (macOS: Ctrl+⌘+Shift+4; Windows: Win+Shift+S), lalu tekan **Ctrl+V** di prompt. Di
  Windows Terminal, Ctrl+V dipakai terminalnya sendiri, jadi pakai **Alt+V**.
- Gambarnya disimpan sebagai lampiran dan `[Gambar #1]` muncul di pesanmu. Tulis pertanyaanmu di sekitarnya lalu
  Enter. Hapus teks `[Gambar #1]` kalau batal melampirkan.
- **Seret file gambar atau PDF ke jendela terminal**: path-nya otomatis berubah menjadi lampiran (`[Gambar #2]`).
- Tanpa gambar di clipboard, Ctrl+V menempel teksnya seperti biasa.
- Lewat SSH, server tidak bisa melihat clipboard komputermu: pakai `@path` untuk file di server, atau GUI lewat SSH
  tunnel (bagian 16.1). Di Linux butuh `wl-paste` (Wayland) atau `xclip` (X11).

### 7.3 `# catatan`: memori proyek

```text
› # selalu jalankan test dengan python3 -m unittest
✓ Disimpan ke memori proyek (CLAUDE.md)
```

Catatan ditambahkan sebagai butir `- …` ke `CLAUDE.md` (dibuat kalau belum ada). Claude membaca file ini di setiap
sesi, dan langsung diberi tahu tentang catatan baru. Baris yang diawali `##` tidak dianggap catatan.

`/memory` menampilkan semua file memori yang dibaca Claude untuk folder ini (CLAUDE.md proyek dan folder induknya,
`CLAUDE.local.md`, dan memori user `~/.claude/CLAUDE.md` yang hanya dimuat dengan `--user-settings`):

```text
› /memory
Memori yang dibaca Claude di folder ini:
   1. ~/.claude/CLAUDE.md  memori user (semua proyek) · 12 baris · tidak dimuat (aktifkan dengan --user-settings)
   2. CLAUDE.md  memori proyek (ikut di git) · 8 baris
Buka di editor: /memory edit [nomor] · tambah catatan: /memory add <catatan> (atau # catatan)
```

`/memory edit` membuka `CLAUDE.md` proyek di editor (`$VISUAL`/`$EDITOR`, kalau tidak ada: nano/vim, Notepad di
Windows); `/memory edit 1`, `/memory edit lokal` (`CLAUDE.local.md`) atau `/memory edit user` membuka file lain.
Kalau isinya berubah, Claude diberi tahu dan membaca ulang file itu di pesan berikutnya. Di GUI, file dibuka dengan
editor teks bawaan komputer.

### 7.4 Mengetik saat Claude bekerja

<img src="images/terminal-typing.svg" width="100%" alt="Claude sedang mengerjakan permintaan berikutnya. Prompt tetap bisa dipakai, baris spinner menampilkan 'Tinkering… (2s · ↓ 16 tokens · esc to interrupt)', dan sebuah pesan susulan menunggu di bawahnya: 'read by Claude after this step: use assertRaises please'.">

Kolom chat tidak pernah terkunci. Selagi Claude bekerja, prompt tetap ada di bawah layar, dan apa yang kamu
ketik di situ diperlakukan seperti di Claude Code:

**Pesan biasa langsung dikirim.** Tekan Enter, dan pesanmu diteruskan ke Claude saat itu juga; Claude membacanya
begitu langkah (tool) yang sedang berjalan selesai, lalu menyesuaikan kerjanya tanpa memulai dari awal. Ini
cocok untuk mengoreksi arah ("jangan ubah file config", "pakai pytest, bukan unittest") atau menambah permintaan
selagi Claude masih mengerjakan permintaan pertama. Sampai Claude membacanya, pesan itu tampil di toolbar:

```text
  ⏳ dibaca Claude setelah langkah ini: pakai pytest, bukan unittest
```

Begitu Claude membacanya, pesannya dicetak di transkrip sebagai `› pakai pytest, bukan unittest`, tepat di titik
Claude menerimanya, dan Claude melanjutkan dengan instruksi baru itu. Kalau giliran keburu selesai sebelum
pesanmu terbaca (misalnya Claude cuma sedang menulis jawaban, tanpa tool), pesan itu otomatis menjadi giliran
berikutnya: spinner tetap jalan, dan kamu akan melihat dua baris `✓ Selesai`, satu untuk tiap giliran. Lampiran
`@file` dan output `!command` yang tertunda ikut dikirim seperti biasa, dan pesan susulan juga menjadi titik
`/rewind`.

**Perintah menunggu giliran selesai.** `/perintah` (misalnya `/clear`, `/goal`, `/compact`), `!command`, dan
`# catatan` tidak dijalankan di tengah giliran. Mereka antre, tampil di toolbar sebagai
`⏳ setelah giliran selesai: /clear`, dan dijalankan berurutan begitu giliran berakhir, dicetak sebagai `› /clear`
seolah-olah baru kamu ketik. Begitu ada yang antre, pesan biasa yang kamu ketik sesudahnya ikut antre di
belakangnya, supaya urutannya tetap seperti yang kamu ketik. Salah antre? Tekan **↑** di kolom kosong untuk
mengambil kembali ketikan terakhir dari antrean ke prompt, lalu edit atau hapus.

**Sebagian perintah langsung jalan**, karena hanya membaca sesuatu atau mengubah setelan: `/tasks`, `/stop`, `/help` (atau
`?`), `/status`, `/cost`, `/wrapped`, `/copy`, `/mode`, `/allow`, `/guard`, `/limit`, `/poke`, `/autoreview`, `/speak`,
`/btw`, dan `/catchup`. Outputnya dicetak di atas prompt, dan Claude terus bekerja.

**Yang lain tetap seperti biasa.** Ketikan yang belum kamu kirim tidak pernah hilang: pertanyaan izin (bagian 6)
muncul di atas prompt dan ketikanmu kembali setelah dijawab, begitu juga saat antrean diproses. Esc menghentikan
giliran; kalau ada pesan susulan yang belum terbaca, Claude langsung mengerjakan pesan itu
(`⏹ Dihentikan oleh user · lanjut ke pesan susulan`). Ctrl+D saat Claude bekerja bertanya dulu, karena keluar
akan menghentikan giliran.

### 7.5 Menyalin jawaban dan perintah (`/copy`)

Memblok command di terminal dengan mouse sering ikut membawa spasi tepi dan potongan baris dari layar. Karena itu
tiap blok kode di jawaban Claude diberi nomor, yang tertulis samar di bawahnya:

```text
 python3 -m unittest -v
  📋 /copy 2
```

- `/copy 2` menyalin blok kode nomor 2, persis seperti yang ditulis Claude.
- `/copy` menyalin seluruh jawaban terakhir Claude (Markdown).

Keduanya bisa dipakai walaupun Claude sedang bekerja, dan nomornya tetap sama selama sesi, juga sesudah `/clear`.
Di komputer sendiri, teksnya langsung masuk clipboard (`✓ Blok kode 2 disalin ke clipboard`): lewat `pbcopy` di
macOS, clipboard Windows, atau `wl-copy`, `xclip`, `xsel` di Linux. Lewat SSH, teksnya dikirim ke terminalmu
dengan escape OSC 52, yang diubah jadi salinan oleh banyak terminal (misalnya Windows Terminal, kitty, WezTerm, dan
iTerm2 kalau akses clipboard diizinkan di pengaturannya). Hasilnya tidak bisa dipastikan, jadi teksnya juga dicetak
polos di antara dua garis, siap diblok dengan mouse. Di GUI, pakai tombol salin atau ketik `/copy` di kolom pesan.

## 8. Mengendalikan Claude saat bekerja

| Tombol atau perintah | Efek |
|---|---|
| Enter (saat Claude bekerja) | kirim pesan susulan: dibaca Claude setelah langkah yang sedang jalan selesai; `/perintah`, `!command` dan `# catatan` antre sampai giliran selesai (7.4) |
| Esc atau Ctrl+C (saat Claude bekerja) | hentikan giliran sekarang. Konteks tetap ada; ketik instruksi baru atau `lanjutkan`. |
| ↑ (di kolom kosong, saat ada antrean) | ambil kembali ketikan terakhir dari antrean |
| Ctrl+C dua kali dalam 2 detik (di prompt) | keluar |
| Ctrl+D (di prompt) | keluar; saat Claude bekerja: tanya dulu |
| `/rewind` | kembalikan file ke kondisi sebelum prompt tertentu |

### 8.1 `/rewind`

```text
› /rewind
Kembalikan file ke kondisi sebelum prompt:
   1 tambahkan validasi input
   2 jalankan test-nya, lalu perbaiki kalau ada yang gagal
Pilih (↑↓ lalu Enter, atau nomor · Esc batal) › 1
✓ File dikembalikan ke kondisi sebelum: tambahkan validasi input
```

- Daftarnya berisi sampai 10 prompt terakhir di percakapan ini; nomor 1 adalah yang paling baru.
- Yang dikembalikan hanya perubahan lewat tool edit Claude (`Edit`, `Write`, …). Efek command Bash (mis. `rm`,
  `git commit`, `npm install`) **tidak** ikut dikembalikan; pakai git untuk itu.
- Claude diberi tahu bahwa kamu melakukan rewind, jadi ia tidak bingung di pesan berikutnya.

### 8.2 Pemulihan otomatis

Kalau mesin Claude crash atau koneksi putus, CodeBoy menyambung ulang sendiri (maksimal 3 kali
berturut-turut) dan melanjutkan percakapan yang sama:

```text
🔄 Menyambung ulang (1/3)… percakapan dilanjutkan, konteks tetap ada.
Tugas terakhir terhenti. Ketik 'lanjutkan' untuk meneruskan, atau beri instruksi lain.
```

### 8.3 Komputer tidak tidur

Di macOS dan Windows, selama CodeBoy berjalan, komputer dicegah tidur (di macOS seperti `caffeinate -i`;
di Windows layar tetap boleh mati) supaya pekerjaan panjang tidak terputus. Pencegahan ini berhenti otomatis saat
kamu keluar. Kalau tidak mau, set environment variable `CCMINI_NO_CAFFEINATE=1`, misalnya
`CCMINI_NO_CAFFEINATE=1 codeboy` (di PowerShell: `$env:CCMINI_NO_CAFFEINATE = 1` lalu `codeboy`).

### 8.4 Bunyi saat Claude butuh kamu

Kalau satu giliran sudah berjalan minimal 30 detik, terminal berbunyi sekali saat Claude selesai atau bertanya
(izin, rencana, atau pertanyaan pilihan), siapa tahu kamu sedang di jendela lain. Matikan dengan
`CCMINI_NO_BELL=1`. Di GUI, gunakan tombol 🔔 (bagian 4.1).

### 8.5 Kena limit API: lanjut otomatis atau manual

Kalau giliran berhenti karena limit API, misalnya rate limit (429), batas pemakaian bulanan di Console ("You will
regain access on …"), atau server Anthropic sedang penuh (529), CodeBoy menghitung kapan limit reset
lalu bertanya:

```text
✗ Berhenti (kena limit)
⏸ Kena rate limit API · reset sekitar 14:05:30 (58s lagi)
Lanjutkan bagaimana?
❯ 1 Lanjut otomatis saat limit reset (14:05:30)
  2 Selalu lanjut otomatis kalau kena limit (jangan tanya lagi)
  3 Saya lanjutkan sendiri nanti (diberi tahu saat reset)
```

- **Otomatis**: toolbar menghitung mundur (`⏸ limit · lanjut otomatis 52s`). Saat reset, CodeBoy
  mengirim `lanjutkan` sendiri dan Claude meneruskan pekerjaannya. Kalau kamu mengirim pesan lain sebelum reset,
  lanjut otomatis batal. Kalau sudah 5 kali berturut-turut lanjut otomatis tetap kena limit, yang berikutnya
  dilanjutkan manual supaya tidak berputar terus.
- **Manual**: kamu diberi tahu saat limit reset (bel terminal, atau notifikasi di GUI); ketik `lanjutkan`.

Di GUI pertanyaannya muncul sebagai kartu pilihan, dan hitung mundurnya tampil di bar bawah.

| Perintah | Fungsi |
|---|---|
| `/limit` | lihat pilihan sekarang dan status menunggu |
| `/limit otomatis` / `manual` / `tanya` | pilihan bawaan saat kena limit (disimpan di `~/.config/claude-code-mini/prefs.json`) |
| `/limit batal` | berhenti menunggu |
| `/limit sekarang` | coba lanjutkan sekarang juga |

`/limit` bisa diketik kapan saja, juga saat menunggu (misalnya ganti dari manual ke otomatis). Pilihan bawaan juga
bisa diberikan lewat `--on-limit otomatis|manual|tanya` atau environment variable `CCMINI_ON_LIMIT`. Di mode `-p`,
`--on-limit otomatis` menunggu reset lalu melanjutkan sendiri (maksimal 5 kali); tanpa itu, jam reset dan perintah
`--resume` untuk melanjutkan ditampilkan.

"Reset sekitar" berarti API tidak menyebut jamnya: limit per menit selesai setelah kira-kira satu menit. Kalau yang habis
adalah batas biaya dari Console, jam pastinya ditampilkan, sering kali tanggal 1 bulan depan, dan baris sesudah `→`
menyebut di mana batasnya bisa dinaikkan kalau kamu tidak mau menunggu:

| Yang habis | Tempat menaikkannya |
|---|---|
| batas biaya yang dipasang organisasimu sendiri | [Spend limits](https://platform.claude.com/spending/spend-limits) |
| batas biaya workspace dari key itu | [Workspaces](https://platform.claude.com/settings/workspaces) |
| batas bulanan dari usage tier-mu | [Rate limits](https://platform.claude.com/spending/rate-limits) |

Catatan: kredit yang habis ("credit balance is too low") bukan limit dengan jam reset. Isi saldo dulu di Console.

### 8.6 Pertanyaan sampingan, dorongan, dan mengejar ketinggalan

- **`/btw <pertanyaan>`** menanyakan sesuatu sementara Claude terus bekerja, misalnya `/btw parse_limit itu ngapain?`.
  Jawabannya datang dari proses terpisah yang tahu isi percakapan tapi hanya bisa membaca file. Jawaban itu tampil di
  panelnya sendiri dan tidak masuk ke percakapan.
- **Dorongan saat Claude berhenti di tengah jalan.** Kalau giliran selesai padahal todo list Claude masih ada yang terbuka,
  Claude diminta melanjutkan: paling banyak dua kali per pesan, dan tidak saat ia bertanya kepadamu atau saat goal atau
  tugas background sedang berjalan. `/poke off` mematikannya.
- **`/catchup`** menceritakan apa yang terjadi selagi kamu melihat ke tempat lain: di GUI, status, jawaban terakhir, dan
  file yang diedit di tiap percakapan lain; di terminal, tugas background dan `/paralel` yang sudah selesai.

## 9. Mengelola percakapan

Setiap percakapan tersimpan otomatis per folder oleh Claude Code, di `~/.claude/projects/`.

| Cara | Fungsi |
|---|---|
| `codeboy -c` | lanjutkan percakapan terakhir di folder ini |
| `codeboy -r` | pilih dari daftar percakapan lama |
| `codeboy --resume <ID>` | lanjutkan percakapan tertentu (ID-nya ditampilkan saat keluar) |
| `/resume` | pindah ke percakapan lama tanpa keluar |
| `/clear` (atau `/new`) | mulai percakapan baru (konteks lama dibuang) |
| `/fork` | lanjut di salinan percakapan ini untuk mencoba arah lain; aslinya tetap di riwayat |
| `/compact [instruksi]` | ringkas percakapan supaya konteks lega (perintah Claude Code) |
| `/context` | lihat pemakaian konteks dan rinciannya per kategori |
| `/export` / `/export catatan.md` | simpan percakapan ini sebagai file Markdown di folder proyek |

Contoh daftar di `/resume` atau `-r`:

```text
Percakapan lama di folder ini:
   1    5 menit lalu  jalankan test-nya, lalu perbaiki kalau ada yang gagal ⎇ main
   2      2 jam lalu  tambahkan fitur ekspor CSV ⎇ fitur/csv
Pilih (↑↓ lalu Enter, atau nomor · Esc batal) ›
```

Daftarnya berisi 20 percakapan terbaru, atau 200 kalau bisa dijelajahi dengan ↑/↓. `/search` menemukan yang lebih lama dari
isinya (bagian 22), dan `/resume ID` membuka yang mana pun.

Saat percakapan dilanjutkan, beberapa pesan terakhirnya ditampilkan sebagai pengingat. Auto-compact Claude Code
tetap aktif: kalau konteks hampir penuh, percakapan diringkas otomatis.

**Edit pesan lama (`/edit`).** Pilih salah satu pesanmu (di GUI: arahkan kursor ke pesannya lalu klik ✎). Pilih
apakah file ikut dikembalikan; percakapan lalu lanjut dari tepat sebelum pesan itu, dan pesannya kembali ke kolom
ketik untuk diubah lalu dikirim lagi. Percakapan aslinya tetap ada di riwayat seperti semula (ini cabang baru).

## 10. Model, effort, dan biaya

| Alias | Model |
|---|---|
| `opus` (bawaan) | `claude-opus-5-6` |
| `sonnet` | `claude-sonnet-5-6` |
| `haiku` | `claude-haiku-5-5` |
| `fable` | `claude-fable-5-2` |
| `opus-5.5` | `claude-opus-5-5` (versi sebelumnya) |
| `sonnet-5.5` | `claude-sonnet-5-5` (versi sebelumnya) |

Daftar di atas diperbarui otomatis dari mesin Claude Code setiap kali tersambung, jadi alias selalu menunjuk model
terbaru yang dikenal mesinnya atau CodeBoy. Versi lain bisa diketik seperti menyebutnya: `/model opus 5.5`,
`--model sonnet-5.5`.

**Opus 5.6 butuh retensi data 30 hari.** Kalau organisasimu memakai zero data retention, Anthropic menolaknya dengan
pesan error; pakai `opus-5.5`, harganya sama, atau minta admin menyalakan [retensi
data](https://platform.claude.com/data-controls/retention) untuk satu workspace. Opus 5.6 dan Sonnet 5.6 juga memakai effort `medium` kalau kamu tidak
memilih (Sonnet 5.5 memakai `high`): naikkan dengan `/effort high` untuk pekerjaan yang sulit.

- Saat start: `codeboy --model sonnet` (atau ID lengkap model lain).
- Di tengah sesi: `/model` menampilkan daftar model dan harganya untuk dipilih (↑/↓ lalu Enter), `/model haiku`
  menggantinya. Di GUI: pilihan **Model** di bar bawah, lengkap dengan harga per juta token.
- `--effort low|medium|high|xhigh|max` mengatur seberapa keras Claude berpikir (`auto`: setelan model). Makin
  tinggi makin teliti, tapi lebih lambat dan lebih mahal.
- Di tengah sesi: `/effort` menampilkan daftar tingkatnya untuk dipilih, `/effort high` menggantinya mulai permintaan berikutnya
  (tanpa restart), `/effort auto` kembali ke bawaan model. Di GUI: pilihan **Effort** di bar bawah.
- Model dan effort yang kamu pilih lewat `/model`, `/effort`, atau menu GUI juga dipakai saat start berikutnya. `--model`
  dan `--effort` menang untuk run itu saja, sedangkan `-p` dan `--queue` selalu memakai bawaan.
- `--budget 5` membatasi biaya sesi ini sampai $5. Kalau tercapai, Claude berhenti dengan pesan
  `✗ Berhenti: batas budget $5 tercapai.`
- `/cost` menampilkan total biaya sesi ini, lalu rangkuman dari catatan di komputermu: hari ini, 7 hari, dan 30 hari
  terakhir, serta per model. Catatannya ada di `~/.local/share/claude-code-mini/usage.jsonl` (waktu, biaya,
  token, model, dan folder; bukan isi percakapan).
- `/wrapped` merangkum pemakaianmu: jumlah giliran, biaya, hari tersibuk, hari berturut-turut terpanjang, model dan proyek
  favorit (`/wrapped year`, `/wrapped all`; tambahkan `save` untuk menyimpannya sebagai file Markdown).
- `/status` merangkum sesi: folder, model, mode, sumber auth, session ID, versi
  Claude Code, tugas background, goal, dan biaya.

**Saat cache sudah dingin.** Anthropic menyimpan konteks percakapan di cache selama kira-kira 5 menit, sehingga pesan
berikutnya jauh lebih murah. Kalau kamu kembali setelah lebih lama dari itu, seluruh konteks dibaca lagi dengan harga
penuh; CodeBoy memberi tahu, lengkap dengan jumlah token dan biaya tambahannya. `CCMINI_NO_CACHE_NOTICE=1`
menyembunyikan pemberitahuannya.

Tips hemat:

- Pakai `haiku` untuk tugas ringan (penjelasan singkat, rename), `sonnet`/`opus` untuk pekerjaan berat.
- `/clear` saat ganti topik, `/compact` kalau percakapan sudah panjang.
- Lampirkan file seperlunya saja.
- Selalu pasang `--budget` untuk pekerjaan panjang atau otomatis.

**Dashboard biaya (GUI).** Klik angka biaya di bar bawah (atau ketik `/cost`): biaya hari ini, 7 hari, 30 hari, dan
jumlah giliran, grafik per hari (arahkan kursor atau Tab ke harinya untuk melihat angkanya), plus rincian per model
dan per folder proyek, dengan tampilan tabel. Batas harian dan bulananmu serta penghematan dari cache prompt juga ada di
sana. Datanya dari catatan lokal `usage.jsonl`; tagihan resminya tetap di console Anthropic.

## 11. Agent dan command di background

Claude bisa menjalankan command yang lama (server dev, build, test suite) atau sub-agent di background, sambil
tetap melayanimu. Cukup minta, misalnya:

- `jalankan npm run dev di background, lalu cek apakah halaman utama bisa dibuka`
- `pakai agent background untuk mencari semua pemakaian fungsi hitung_pajak; sementara itu jelaskan struktur foldernya`

Selama tugas berjalan, toolbar kira-kira terlihat seperti ini:

```text
  ⏵⏵ auto-terima edit (shift+tab)  ·  opus-5-6 · konteks 9% · $0.0412  ·  ⧗ 2 background (/tasks)
  ⧗ #1 Jalankan server dev · bash · 1m 05s · ⎿ ready on http://localhost:3000
  ⧗ #2 Cari pemakaian hitung_pajak · agent · 40s · 12 tool · 8.1k token · Grep(hitung_pajak)
```

- Progres tampil live di bawah prompt dan diperbarui tiap detik, bahkan saat kamu sedang mengetik. Untuk command,
  yang tampil adalah baris output terakhirnya; untuk agent, aktivitas terakhirnya.
- Log aktivitas agent dicetak di atas prompt. `/tasks log` mematikan atau menyalakannya.
- Begitu tugas selesai, CodeBoy mengumumkannya dan Claude **otomatis menanggapi hasilnya**
  (`✓ Respons otomatis selesai`). Esc menghentikan respons otomatis itu.
- Permintaan izin dari agent background muncul di atas prompt, lengkap dengan nama agent-nya.

| Perintah | Fungsi |
|---|---|
| `/tasks` | daftar semua agent dan tugas background (yang berjalan maupun yang selesai) |
| `/tasks 2` | detail tugas #2: tugasnya, aktivitas terakhir, dan output terakhir (command) atau laporan (agent) |
| `/tasks log` | nyalakan/matikan log aktivitas di layar |
| `/stop 2` | hentikan tugas #2 (`/kill 2` juga bisa) |
| `/stop all` | hentikan semua tugas background |

Tugas background ikut berhenti kalau proses Claude ditutup (`/exit`, `/clear`, `/resume`); CodeBoy
menanyakannya dulu. Di mode `-p`, CodeBoy menunggu semua tugas background (dan tanggapan Claude atas
hasilnya) selesai sebelum keluar.

## 12. /goal: kerja terus sampai beres

`/goal` membuat Claude terus bekerja sampai kondisi yang kamu tentukan terpenuhi. Fitur ini memakai `/goal`
bawaan Claude Code: setiap kali Claude hendak berhenti, sebuah pemeriksa (model kecil) membaca percakapan dan
menilai apakah kondisinya sudah terpenuhi. Kalau belum, Claude lanjut bekerja di giliran yang sama.

Contoh tampilan:

```text
› /goal semua test lulus (python3 -m unittest exit 0) dan git status bersih, maksimal 20 giliran
🎯 Goal ditetapkan: semua test lulus (python3 -m unittest exit 0) dan git status bersih, maksimal 20 giliran
   Claude langsung mengerjakannya. Tiap kali ia mau berhenti, pemeriksa (model kecil, kena biaya per cek) …
   …
🎯 Cek goal #1 · belum terpenuhi · git status masih menunjukkan perubahan yang belum di-commit
   …
🎯 Goal berakhir: semua test lulus (…) · 1 cek · 1m 12s · biaya $0.0831
   pemeriksa menilai kondisinya terpenuhi — atau mustahil dicapai; lihat jawaban terakhir Claude di atas.
```

| Perintah | Fungsi |
|---|---|
| `/goal <kondisi>` | set goal (mengganti goal sebelumnya) dan langsung mulai |
| `/goal` | status: kondisi, durasi, jumlah cek, alasan cek terakhir, biaya sejak goal diset |
| `/goal clear` | batalkan goal (juga bisa: `stop`, `off`, `reset`, `none`, `cancel`, `batal`, `hapus`) |

Yang perlu diketahui:

- Selama goal aktif, toolbar menampilkan `🎯 goal · 2m 10s · 3 cek` (dengan `⏸` kalau dijeda), dan `/status`
  punya baris Goal.
- Goal tetap aktif untuk pesan-pesan berikutnya, sampai pemeriksa menilainya selesai atau kamu membatalkannya.
- **Esc** hanya menjeda goal (`⏸ Goal dijeda · dihentikan user`). Kirim pesan apa pun (mis. `lanjutkan`) untuk
  meneruskan.
- Kalau Claude berkali-kali berturut-turut dinilai belum memenuhi goal tanpa memakai tool sama sekali, gilirannya
  dihentikan paksa dan goal dijeda. Biasanya ini tanda kondisinya tidak bisa dibuktikan dari percakapan, atau
  Claude butuh input darimu. Batasnya bawaan Claude Code (8x) dan bisa diubah dengan
  `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`.
- `🎯 Goal berakhir` sengaja netral: Claude Code tidak memberi tahu apakah kondisinya **terpenuhi** atau pemeriksa
  menilainya **mustahil**. Baca jawaban terakhir Claude untuk memastikan.
- Melanjutkan percakapan (`--resume`, `-c`) ikut memulihkan goal yang belum selesai; `/clear` membatalkannya.
- Di mode `plan`, Claude tidak bisa mengedit file, jadi goal yang butuh perubahan file tidak akan tercapai
  (CodeBoy memperingatkannya). Di mode `default`/`acceptEdits`, command yang belum diizinkan tetap
  ditanya; jawab `2` (jangan tanya lagi), atau pakai `--yolo` di sandbox kalau mau ditinggal.
- Setiap cek adalah satu panggilan API kecil: murah, tapi tetap dihitung. Jumlahnya ikut tampil di statistik
  giliran (`🎯 N cek`).

Menulis kondisi yang baik:

| ✅ Bagus | ❌ Kurang bagus |
|---|---|
| `pytest -q exit 0 dan git status bersih, maksimal 20 giliran` | `kodenya rapi` |
| `curl -s localhost:8000/health mengembalikan {"ok":true}, maksimal 15 giliran` | `server jalan dengan baik` |
| `file docs/API.md ada dan memuat semua endpoint di app/routes.py` | `dokumentasinya lengkap` |

Dua prinsipnya: (1) kondisinya bisa dibuktikan dari output yang terlihat di percakapan, karena pemeriksa tidak
menjalankan apa pun sendiri; (2) beri batas giliran, karena tidak ada batas bawaan.

## 13. Mode sekali jalan (-p) untuk script dan CI

```bash
codeboy ~/proyek -p "jelaskan arsitektur repo ini dalam 10 poin" > ringkasan.txt
codeboy . --model haiku -p "cari TODO yang terlupa dan buat daftarnya"
codeboy . --budget 3 -p "/goal semua test lulus (pytest -q exit 0), maksimal 20 giliran"
```

- Banner tidak ditampilkan; aktivitas dan jawaban Claude dicetak sebagai teks biasa.
- Prompt yang diawali `/` dikirim apa adanya, misalnya `-p "/compact"` atau `-p "/goal …"`.
- **Input dari pipe** ikut dikirim di belakang prompt (maksimal 1 juta karakter), misalnya
  `git diff | codeboy . -p "review perubahan ini"` atau `codeboy . -p "kenapa gagal?" < build.log`.
  Pakai `-p -` kalau seluruh prompt-nya berasal dari pipe: `cat tugas.txt | codeboy . -p -`.
- **`--output-format json`** mencetak satu objek JSON di stdout, sementara aktivitas Claude tetap tampil di stderr.
  Cocok untuk skrip dan CI:

  ```bash
  codeboy . -p "ringkas README" --output-format json > hasil.json
  ```

  ```json
  {"type": "result", "is_error": false, "exit_code": 0, "result": "…jawaban Claude…",
   "session_id": "9f09…", "model": "claude-sonnet-5-6", "num_turns": 1, "duration_ms": 4210,
   "cost_usd": 0.0123, "usage": {"input_tokens": 1200, "output_tokens": 310, …}, "error": null}
  ```

  Saat gagal, `is_error` bernilai `true`, `exit_code` sama dengan exit code proses, dan `error` berisi alasannya
  (misalnya izin yang tidak bisa ditanyakan tanpa terminal). Ambil jawabannya dengan `jq -r .result hasil.json`.
- CodeBoy menunggu tugas background selesai sebelum keluar, paling lama 30 menit (atur dengan
  `CCMINI_BG_TIMEOUT`, dalam detik; `0` = tanpa batas). Kalau batasnya terlewati, exit code-nya 1.
- Kalau goal belum selesai, perintah untuk melanjutkannya ikut ditampilkan:
  `codeboy <folder> --resume <ID>`. Lanjutkan secara interaktif, atau tetap otomatis dengan
  `codeboy <folder> --resume <ID> -p "lanjutkan"`.

Exit code:

| Kode | Arti |
|---|---|
| `0` | sukses |
| `1` | gagal: error, budget habis, pertanyaan izin yang tidak bisa dijawab karena tidak ada terminal, API key belum di-set, atau mesin Claude gagal start |
| `3` | goal dari `/goal` belum selesai, ditolak, atau dihapus karena error |
| `130` | dihentikan dengan Ctrl+C di terminal |

Contoh di script:

```bash
if codeboy . --budget 2 -p "/goal pytest -q exit 0, maksimal 15 giliran"; then
  echo "beres"
else
  echo "belum beres (exit $?)"
fi
```

Soal izin: di mode `-p`, pertanyaan izin tetap muncul kalau ada terminal. Di CI atau cron (tanpa terminal),
pertanyaan izin otomatis ditolak (`✗ Izin Bash ditolak: tidak ada terminal untuk menjawab.`), gilirannya
dihentikan, dan exit code-nya 1. Siapkan aturan izin di `.claude/settings.json` (bagian 15), atau jalankan di
container sekali pakai dengan `--yolo`.

## 14. Perintah bawaan Claude Code dan perintah custom

Perintah yang ditangani CodeBoy sendiri ada di lampiran B. Perintah lain yang dikenal Claude Code
diteruskan apa adanya, misalnya:

- `/compact [instruksi]` untuk meringkas percakapan.
- `/init` untuk membuat `CLAUDE.md` berdasarkan isi proyek.

Daftar lengkapnya (tergantung versi Claude Code dan isi proyekmu) ada di `/help`, di bagian "Perintah Claude Code /
proyek", dan muncul saat kamu menekan Tab setelah `/`.

### Perintah custom

Buat file Markdown di `.claude/commands/` proyek. Nama file menjadi nama perintah:

```bash
mkdir -p .claude/commands
cat > .claude/commands/rilis.md <<'EOF'
Siapkan rilis versi $ARGUMENTS:
1. Perbarui CHANGELOG.md dari commit sejak tag terakhir.
2. Naikkan versi di pyproject.toml.
3. Jalankan test; berhenti kalau ada yang gagal.
EOF
```

Lalu di CodeBoy ketik `/rilis 1.4.0`. `$ARGUMENTS` diganti dengan teks setelah nama perintah.

## 15. Konfigurasi per proyek

Bawaan CodeBoy hanya membaca pengaturan **tingkat proyek**:

| File | Fungsi |
|---|---|
| `CLAUDE.md` | instruksi permanen untuk Claude: cara menjalankan test, gaya kode, larangan. Buat dengan `/init`, tambah dengan `# catatan`. |
| `.claude/settings.json` | aturan izin bersama (boleh di-commit) |
| `.claude/settings.local.json` | aturan izin pribadi; jawaban "2 (jangan tanya lagi)" disimpan di sini. Sebaiknya dimasukkan ke `.gitignore`. |
| `.claude/commands/*.md` | perintah custom (bagian 14) |
| `.codeboy.json` | aksi proyek untuk `/run` (bagian 20), prompt siap pakai (bagian 22), dan command yang ditanyakan penjaga (bagian 6.8). Proyek yang baru punya `.claude-code-mini.json`, nama sampai versi 1.9.0, juga tetap jalan |

Pengaturan tingkat user (`~/.claude/settings.json`, `~/.claude/CLAUDE.md`, skill, agent, perintah dan plugin di
`~/.claude/`) tidak dipakai, supaya hook atau plugin dari instalasi Claude Code biasa tidak ikut jalan (dan memakan
biaya API) tanpa disengaja. Kalau memang mau memakainya, jalankan dengan `--user-settings` (atau set
`CCMINI_USER_SETTINGS=1`). `/status` menunjukkan setelan mana yang sedang dimuat. Pengaman API key tetap berlaku:
kalau setelan user membuat Claude memakai login lain, CodeBoy berhenti (bagian 18).

Contoh `.claude/settings.json`:

```json
{
  "permissions": {
    "allow": ["Bash(npm test:*)", "Bash(npm run lint)", "Bash(git status)", "Bash(git diff:*)"],
    "deny": ["Bash(git push:*)", "Read(./.env)"]
  }
}
```

## 16. Memakai di server Ubuntu lewat SSH

```bash
ssh -i kunci.pem ubuntu@ALAMAT-SERVER
sudo apt update && sudo apt install -y python3 python3-venv git tmux
git clone https://github.com/imransetiadi/claude-code-mini.git
python3 claude-code-mini/claude-code-mini.py --setup
```

Lalu simpan API key (bagian 3.3, versi bash) dan, kalau diminta, tambahkan `~/.local/bin` ke PATH.

Pakai **tmux** supaya pekerjaan tidak mati saat koneksi SSH putus:

```bash
tmux new -s ccm              # buka sesi tmux bernama ccm
codeboy ~/proyek    # bekerja seperti biasa
# lepas dari sesi: tekan Ctrl+B lalu D (CodeBoy tetap berjalan di server)
tmux attach -t ccm           # sambung lagi nanti
```

Tips:

- Jangan jalankan sebagai root. Mode YOLO ditolak Claude Code untuk root (kecuali `IS_SANDBOX=1` di container/VM
  sekali pakai).
- Mau menjalankan langsung dari laptop tanpa masuk shell, misalnya `ssh server 'CodeBoy … -p …'`?
  `~/.bashrc` bawaan Ubuntu berhenti lebih awal untuk shell non-interaktif, jadi PATH yang ditaruh di bagian
  bawahnya tidak terbaca. Pakai path lengkapnya: `ssh server '~/.local/bin/codeboy … -p …'`. Key yang
  disimpan dengan `--set-key` (atau installer) tetap terbaca karena CodeBoy membacanya sendiri dari
  `~/.config/claude-code-mini/api_key`.

### 16.1 GUI di server lewat SSH tunnel

GUI juga bisa dipakai untuk CodeBoy yang berjalan di server. Di server (sebaiknya di dalam tmux):

```bash
codeboy ~/proyek --gui --no-browser
```

Lalu di laptopmu, sambungkan port-nya lewat SSH dan buka alamat yang dicetak di server (lengkap dengan `?t=…`) di
browser laptop:

```bash
ssh -i kunci.pem -L 8765:127.0.0.1:8765 ubuntu@ALAMAT-SERVER
```

Kalau server memakai port lain (tercetak di alamatnya), ganti kedua angka `8765` dengan port itu. Server GUI tetap
hanya mendengarkan di `127.0.0.1` server, jadi tidak terbuka ke internet; aksesnya cuma lewat tunnel SSH-mu.

### 16.2 GUI dari HP atau komputer lain (`--host`)

- `--host tailscale`: bisa dibuka lewat [Tailscale](https://tailscale.com) (terenkripsi, hanya perangkatmu sendiri).
  Cara yang disarankan.
- `--host 192.168.1.5` (alamat LAN komputer ini) atau `--host 0.0.0.0` (semua jaringan): bisa dibuka di jaringan
  lokal, lewat HTTP tanpa enkripsi, jadi hanya di jaringan yang kamu percaya.

Terminal lalu mencetak alamat untuk perangkat lain (`Dari HP / komputer lain`), tetap dengan token; buka alamat itu
di HP. Siapa pun yang memegang alamat itu bisa mengendalikan Claude di komputer ini (termasuk menjalankan command):
jangan dibagikan, dan jangan dipakai bersama `--yolo`. Nama host selain milik komputer ini ditolak (perlindungan DNS
rebinding); tambahkan nama MagicDNS Tailscale dengan `--allow-host nama.tailnet.ts.net` kalau mau memakainya.

Alamatnya juga ditampilkan sebagai kode QR untuk dipindai HP, di terminal (`CCMINI_NO_QR=1` menyembunyikannya) dan di
menu **⋯ → Buka di ponsel**. Di komputernya sendiri, jendelanya tetap terbuka seperti biasa.

Kalau halamannya tidak terbuka di HP: pastikan HP memakai Wi-Fi yang sama (atau Tailscale di HP menyala). Di Windows,
saat pertama kali muncul pertanyaan firewall tentang Python, pilih **Izinkan** untuk jaringan privat.

Yang berbeda di HP:

- **Enter di keyboard layar** membuat baris baru; pesan dikirim dengan tombol panah.
- **Layar mati atau pindah jaringan** tidak menghentikan Claude. Saat halamannya dibuka lagi, halaman menyambung sendiri
  dan menampilkan yang terjadi sementara itu.
- **Tombol mikrofon tidak tampil** di alamat `http://` dengan angka IP, karena browser hanya mengizinkan mikrofon di
  `https` atau `localhost`. Pakai tombol mikrofon di keyboard HP.
- **Notifikasi** saat halamannya tidak dibuka: atur dengan `/notify` (bagian 22), misalnya lewat aplikasi ntfy.

## 17. Update dan uninstall

Update ke versi terbaru cukup dengan satu perintah:

```bash
codeboy --update
```

Perintah ini mengunduh `claude-code-mini.py` dari [rilis](https://github.com/imransetiadi/claude-code-mini/releases) terbaru
di GitHub dan memasangnya bersama library-nya (termasuk mesin Claude Code) di samping versi yang kamu punya. Jendela
CodeBoy yang masih terbuka boleh dibiarkan, tapi tetap memakai versi lama sampai kamu menutup dan membukanya lagi.

**Kalau ada yang gagal di tengah jalan**, versi yang kamu punya tetap ada. Versi baru dipasang dulu di sampingnya, lalu
benar-benar dijalankan sekali, dan baru setelah itu perintah `codeboy` berpindah ke versi baru, dalam satu langkah.
Jadi kalau internet putus, disk penuh, ada library yang tidak bisa dipasang, versi barunya tidak jalan di komputermu, atau
komputer mati di tengah update, perintahnya tetap membuka versi lama. `--update` ditutup dengan apa yang terjadi, misalnya:

```text
✗ Versi 1.9.1 tidak jadi dipasang: disk penuh (sisa 212 MB; sementara butuh sekitar 1 GB). Tidak ada yang diubah: kamu tetap memakai versi 1.9.0.
```

Kalau update terputus tanpa sempat mengatakannya (terminal ditutup, listrik mati), CodeBoy memberitahumu saat dibuka
berikutnya. Sisa update yang belum selesai dibersihkan sendiri; jalankan saja `--update` lagi.

Selama update dibutuhkan sekitar 1 GB ruang disk kosong. Sesudahnya versi sebelumnya tetap disimpan untuk `--rollback`; file
yang sama di keduanya hanya memakan tempat satu kali.

Sebelum ada yang diganti, file-nya harus cocok dengan checksum SHA-256 yang dicatat GitHub untuk rilis itu. Unduhan yang
terputus atau berubah di jalan jadi ketahuan. Ini tidak melindungi dari orang yang bisa menerbitkan rilis di repositori ini,
karena checksum-nya berasal dari tempat yang sama. Installer memeriksa file dengan cara yang sama.

**Di GUI**, strip di atas halaman (atau **⋯ > Cek versi baru**) melakukan hal yang sama lewat tombol. Kamu bisa terus bekerja
selama pemasangan. Setelah itu pilih **Mulai ulang sekarang**, atau **Mulai ulang setelah Claude selesai**: aplikasi mulai lagi
di alamat yang sama, halamannya dimuat ulang sendiri, dan percakapan yang terbuka serta teks yang belum dikirim kembali. Kalau
dimulai ulang saat Claude bekerja, jawaban itu dan command yang sedang jalan berhenti; percakapannya kembali, dan pesan yang
belum dibaca Claude ada di kolom pesan, siap dikirim lagi. Versi baru
yang tidak bisa jalan tidak akan dipakai. Kalau update gagal, strip itu mengatakan sebabnya, dan kamu tetap bekerja di versi
yang kamu punya.

**Kembali ke versi sebelumnya.** Setiap update menyimpan versi yang digantikannya, lengkap dengan library-nya, jadi kembali ke
sana hanya sebentar dan tidak butuh internet. Kalau versi barunya bermasalah:

```bash
codeboy --rollback          # versi sebelum update terakhir
codeboy --rollback 1.5.0    # atau satu rilis tertentu
```

Menjalankan `--rollback` sekali lagi mengembalikan versi yang lebih baru. Percakapan, setelan, dan API key-mu tidak
disentuh. `codeboy --doctor` menunjukkan versi yang disimpan. Kalau tidak ada versi lain yang tersimpan,
`--rollback` mengatakannya dan tidak mengubah apa pun; sebutkan versinya, seperti pada baris kedua.

Tidak perlu rajin mengecek sendiri: kira-kira dua kali sehari CodeBoy melihat GitHub di background. Kalau
ada versi baru, saat mulai muncul `⬆ Versi baru CodeBoy tersedia. Update dengan:  codeboy --update`,
dan di GUI ada strip di atas halaman. Matikan pengecekan ini dengan `CCMINI_NO_UPDATE_CHECK=1`.

Menjalankan lagi perintah installer ([bagian 3.0](#30-cara-tercepat-installer-sekali-jalan)) juga bisa.

Kalau memasang manual dari hasil `git clone`, `--update` memperbarui perintah yang terpasang, tapi tidak folder
clone-mu. Supaya keduanya sama, update dari folder clone:

```bash
cd ~/claude-code-mini     # folder hasil git clone
git pull
python3 claude-code-mini.py --setup
```

Kalau hanya ingin memperbarui library (mis. `claude-agent-sdk` yang membawa mesin Claude Code terbaru):

```bash
codeboy --setup
```

Untuk uninstall aplikasi dengan jendela sendiri, lihat [bagian 3.8](#38-aplikasi-dengan-jendela-sendiri). Selebihnya, hapus dulu
ikon aplikasinya (bagian 3.7), lalu file-filenya:

```bash
codeboy --remove-app
rm -f ~/.local/bin/codeboy ~/.local/bin/claude-code-mini ~/.claude-code-mini_history
rm -rf ~/.local/share/claude-code-mini ~/.config/claude-code-mini
```

Hapus juga blok `# >>> claude-code-mini >>>` sampai `# <<< claude-code-mini <<<` dari installer (atau baris
`export ANTHROPIC_API_KEY=…`/PATH yang kamu tambahkan sendiri) di `~/.zshrc`, `~/.bashrc` atau `~/.bash_profile`,
dan folder clone kalau ada. Riwayat percakapan ada di `~/.claude/projects/` (dipakai bersama Claude Code resmi);
hapus manual kalau perlu.

Di Windows (PowerShell), update:

```powershell
cd ~\claude-code-mini; git pull; py claude-code-mini.py --setup
codeboy --setup    # library saja
```

Jendela CodeBoy lain boleh tetap terbuka selama update. Untuk uninstall, tutup dulu semuanya:

```powershell
codeboy --remove-app
Remove-Item "$HOME\.local\bin\codeboy.exe*", "$HOME\.local\bin\claude-code-mini.exe*", "$HOME\.claude-code-mini_history" -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force "$HOME\.local\share\claude-code-mini"
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", $null, "User")    # kalau key-nya tidak dipakai lagi
```

### 17.1 Mengganti API key (rotate)

Ingin mengganti API key, misalnya rutin diganti berkala atau karena key lama bocor? Buat key baru di halaman
[API keys](https://platform.claude.com/settings/keys), lalu jalankan:

```bash
codeboy --set-key
```

```text
API key sekarang: sk-ant-…a1b2 (~/.config/claude-code-mini/api_key)
Buat key baru di https://platform.claude.com/settings/keys (awalnya sk-ant-…).
Tempel API key baru (tidak tampil di layar; Enter kosong = batal):
→ Mengecek key ke Anthropic …
✓ Key diterima Anthropic
✓ API key baru disimpan: sk-ant-…c3d4 (~/.config/claude-code-mini/api_key)
  CodeBoy langsung memakai key baru, juga di terminal yang sudah terbuka.
  CodeBoy (atau GUI) yang sedang jalan masih memakai key lama sampai ditutup dan dibuka lagi.
  Sudah dicoba dan jalan? Hapus key lama (sk-ant-…a1b2) di https://platform.claude.com/settings/keys
```

Key hanya pernah ditampilkan tersamar: awalan `sk-ant-` dan 4 karakter terakhir, cukup untuk mengenalinya di halaman
API keys. Yang terjadi:

1. Key baru dicek dulu ke Anthropic. Key yang ditolak (`Key ditolak Anthropic (401)`) tidak disimpan, dan key lama
   tetap dipakai. Enter kosong = batal.
2. Key baru menggantikan key lama di tempat yang sama: `~/.config/claude-code-mini/api_key` di macOS dan Linux,
   environment variable user `ANTHROPIC_API_KEY` di Windows.
3. Terminal yang sudah terbuka masih membawa key lama di environment-nya. CodeBoy mengenali bahwa itu key
   yang sudah diganti (yang dicatat hanya sidik jari SHA-256-nya, bukan key-nya) lalu memakai key baru, jadi tidak
   perlu membuka terminal baru. CodeBoy yang sedang jalan, termasuk GUI, tetap memakai key lama sampai
   dibuka ulang.
4. Kalau `~/.zshrc` atau `~/.bashrc` masih berisi baris `export ANTHROPIC_API_KEY=…` yang ditulis manual (dari cara
   instalasi lama), kamu ditawari mengganti baris itu dengan baris yang memuat key tersimpan, supaya program lain
   juga mendapat key baru.

Setelah key baru terbukti jalan, hapus key lama di halaman [API keys](https://platform.claude.com/settings/keys).
Untuk script: tanpa terminal, `--set-key` membaca key dari input, misalnya
`codeboy --set-key < key-baru.txt`.

### 17.2 Backup, atau pindah ke komputer lain

```bash
codeboy --backup                 # file di folder home
codeboy --backup ~/usb/          # atau di folder ini, atau dengan nama ini
```

Perintah ini menyimpan setelan, prompt simpanan, catatan biaya, dan percakapanmu dalam satu file,
`codeboy-backup-TANGGAL.zip`. Di GUI ada di **⋯ > Backup dan pulihkan**; di sana kamu juga bisa memilih
percakapan proyek mana yang ikut.

**Yang tidak ikut**, karena file-nya jadi seperti kata sandi:

- API key-mu. Di komputer lain, simpan dengan `codeboy --set-key` (bagian 17.1);
- alamat notifikasi ponsel (`/notify`);
- server MCP: letaknya di `.mcp.json` tiap proyek, sering berisi token.

Key dan token di dalam percakapan juga dihapus kalau bentuknya dikenal (Anthropic, OpenAI, GitHub, GitLab, Slack, AWS,
Google, npm, Telegram, private key), dan CodeBoy menyebutkan jumlahnya. Tidak semua rahasia bisa dikenali, dan
percakapan memuat ketikanmu serta potongan file-mu, jadi simpan backup ini untuk dirimu sendiri. File proyek, lampiran, dan
versi file untuk `/rewind` juga tidak ikut.

Di komputer lain, pasang CodeBoy lalu pulihkan file-nya:

```bash
codeboy --restore ~/Downloads/codeboy-backup-2026-12-22-1800.zip
```

Isinya ditampilkan dulu, lalu kamu ditanya. **Tidak ada yang sudah ada di sana dihapus atau diganti:**

- percakapan yang sudah ada dilewati, atau dilengkapi pesan yang belum ada. Kalau keduanya sudah berlanjut sendiri-sendiri,
  versi backup menjadi percakapan kedua dengan "(backup)" di judulnya;
- setelan yang berbeda di sana tetap dipakai, kecuali kamu memilih yang dari backup. Setelan yang membuat Claude lebih
  jarang bertanya (`/guard off`, mode auto) atau menjalankan command (`/statusline`) ditanyakan satu per satu;
- prompt simpanan dengan nama yang sama ditaruh di samping punyamu.

Pulihkan hanya file buatanmu sendiri: Claude membaca percakapan yang dipulihkan saat kamu melanjutkannya. Tutup dulu
percakapan yang masih terbuka di jendela lain.

**Dari Windows ke Mac atau Linux, atau sebaliknya.** Bisa dengan file yang sama: folder ditulis ulang dengan cara komputer
yang baru, dan Claude diberi tahu folder serta sistem yang baru saat kamu melanjutkan percakapan. Command `/statusline` dari
sistem lain diberi tanda, karena belum tentu jalan di sana.

**Ke mana proyeknya.** Percakapan terikat pada folder. Proyek di folder home dicari di tempat yang sama di folder home yang
baru. Proyek dari tempat lain, misalnya `D:\kerja\toko` di komputer yang tidak punya drive `D:`, ditaruh dengan namanya sendiri
di folder home (`~/toko`), atau di `~/kerja/toko` kalau ada dua proyek dengan nama yang sama. Percakapan dari worktree
(bagian 20) masuk ke proyeknya sendiri. Letaknya berbeda? Di GUI ada kotak untuk tiap proyek; di terminal, sebutkan dengan
`--map`, boleh lebih dari sekali:

```bash
codeboy --restore backup.zip --map "C:\Users\dana\code=/home/dana/proyek"
```

Folder di atas proyeknya sudah cukup, dan folder baru yang kosong (`--map "/lama/app="`) membuat proyek itu tidak ikut.

Folder proyek yang belum ada bukan masalah: percakapannya tetap disimpan, dan muncul begitu proyeknya kamu salin atau clone ke
folder itu lalu kamu buka. Folder yang masih kurang disebutkan di akhir. Kalau proyeknya ternyata kamu taruh di tempat lain,
pulihkan file yang sama sekali lagi dengan folder itu; yang sudah ada tidak menjadi dobel.

## 18. Troubleshooting

Mulai dari pemeriksaan otomatis. Perintah ini mengecek versi, library, mesin Claude Code, perintah dan PATH, API key
(dengan satu permintaan gratis ke Anthropic), dan Git, lalu menulis cara memperbaikinya di samping yang bermasalah:

```bash
codeboy --doctor
```

```text
>_ codeboy --doctor
✓ Versi       1.6.0 (5d6dbc3, ~/.local/share/claude-code-mini/claude-code-mini.py) · sama dengan GitHub
✓ Sistem      Darwin 25.6.0 · arm64 · Python 3.13.5 (…/venv/bin/python)
✓ Library     claude-agent-sdk 0.2.201 · rich 15.0.0 · prompt_toolkit 3.0.53
✓ Sebelumnya  1.5.0, claude-agent-sdk 0.2.189 disimpan (codeboy --rollback untuk kembali)
✓ Mesin       Claude Code 2.1.354 (bawaan claude-agent-sdk)
✓ Perintah    ~/.local/bin/codeboy (ada di PATH)
✓ API key     sk-ant-…a1b2 (tersimpan) · diterima Anthropic
✓ Git         terpasang

✓ Semua beres.
```

`✓` beres, `!` peringatan, `✗` perlu diperbaiki; baris sesudah `→` adalah perintah yang perlu dijalankan. Kalau minta
bantuan orang lain, kirim output ini (key-nya sudah disamarkan). `codeboy --version` mencetak versinya
dalam satu baris.

**Log dan bundle untuk laporan bug.** CodeBoy mencatat kejadian penting (start, sambung ke mesin, error,
hasil tiap giliran, limit) ke `~/.local/share/claude-code-mini/logs/claude-code-mini.log` (maks 1 MB, plus 3 file
cadangan). Isi pesanmu tidak dicatat, API key disensor, dan folder home ditulis sebagai `~`.
`codeboy --doctor --bundle` menjalankan pemeriksaan di atas lalu menyimpan hasilnya, log, dan `prefs.json`
ke satu file zip di folder sekarang, siap dilampirkan ke laporan bug. Matikan log dengan `CCMINI_NO_LOG=1`.

| Gejala | Penyebab dan solusi |
|---|---|
| `ANTHROPIC_API_KEY belum di-set.` | Belum ada key tersimpan. Simpan dengan `codeboy --set-key` (bagian 3.3). |
| `✗ Dihentikan: Claude memakai auth '…', bukan ANTHROPIC_API_KEY.` | Mesin Claude memakai sumber login lain, jadi CodeBoy sengaja berhenti supaya tidak memotong kuota langganan. Pastikan `ANTHROPIC_API_KEY` ter-export di terminal yang sama. |
| `✗ Butuh Python 3.10 atau lebih baru` | Pasang Python yang lebih baru (bagian 2.1–2.3), lalu jalankan `--setup` dengan Python itu. |
| `✗ Gagal membuat virtualenv`, atau error tentang `ensurepip` | Ubuntu/Debian: `sudo apt install -y python3-venv`, lalu ulangi `--setup`. |
| `✗ pip install gagal` | Cek koneksi internet/proxy ke PyPI, lalu ulangi `--setup`. |
| `codeboy: command not found` | `~/.local/bin` belum ada di PATH (bagian 3.2). Atau buka terminal baru. |
| Installer: `Key ditolak Anthropic (401)` | Key salah ketik, sudah dihapus, atau dari workspace lain. Buat key baru (bagian 2.4) lalu tempel lagi. |
| Error API key tidak valid / sudah dihapus | Buat key baru (bagian 2.4), lalu simpan dengan `codeboy --set-key` (bagian 17.1). |
| Installer: `Key belum bisa dicek` | Installer tidak bisa menghubungi `api.anthropic.com`. Key tetap disimpan; cek internet, proxy, atau firewall. |
| Windows: `running scripts is disabled on this system` | File `install.ps1` yang diunduh dijalankan langsung. Pakai baris `irm … \| iex`, atau `powershell -ExecutionPolicy Bypass -File install.ps1`. |
| `Binary Claude Code tidak ditemukan.` | Instalasi library tidak lengkap. Jalankan `python3 claude-code-mini.py --setup`. |
| `✗ Mesin Claude Code gagal start` | Cek internet/proxy ke `api.anthropic.com` dan keabsahan API key, lalu update dengan `--setup`. Detail error dari mesin Claude tampil di atas pesan ini. |
| `Output tool terlalu besar untuk buffer (64 MB)` | Jalankan dengan `--buffer-mb 128`, atau minta Claude membaca file per bagian. |
| `✗ Berhenti (error API)` | Baris sesudah `→` menjelaskan langkahnya: simpan key yang benar, [isi saldo atau cek pembayarannya](https://platform.claude.com/settings/billing), pilih model lain dengan `/model`, atau cek koneksi dengan `codeboy --doctor`. Baris yang diawali `⚠ Error dari API:` berisi kata-kata API-nya sendiri. |
| `⚠ Rate limit: …`, atau pertanyaan `Lanjutkan bagaimana?` | Batas pemakaian API akunmu tercapai. Lanjut otomatis saat reset, atau nanti sendiri (bagian 8.5), dan cek limit di Claude Console. |
| GUI: `Percakapan ini berhenti: …` | Hanya percakapan ini yang berhenti. Bereskan yang disebut pesannya (misalnya kembalikan folder proyeknya) lalu tekan **Coba lagi**. |
| `⚠ … rusak` saat mulai | File setelan (`prefs.json` atau `config.json`) tidak bisa dibaca, misalnya setelah listrik mati. File itu disimpan di sebelah yang baru dengan nama `….damaged-….json`: salin yang masih kamu perlukan, lalu hapus. |
| Ada yang rusak setelah update | `codeboy --rollback` kembali ke versi sebelumnya (bagian 17). |
| `Claude Code menolak mode YOLO kalau dijalankan sebagai root/sudo` | Jalankan sebagai user biasa. Khusus container/VM sekali pakai: `IS_SANDBOX=1`. |
| Alt+Enter tidak membuat baris baru (macOS) | Aktifkan "Use Option as Meta key" di Terminal, atau akhiri baris dengan `\`. |
| Alt+Enter membuat layar penuh (Windows Terminal) | Itu tombol bawaan Windows Terminal. Akhiri baris dengan `\` lalu Enter. |
| `python` membuka Microsoft Store (Windows) | Python belum terpasang, atau pakai `py`. Pasang: `winget install -e --id Python.Python.3.13`. |
| `The term 'codeboy' is not recognized…` (Windows) | `%USERPROFILE%\.local\bin` belum ada di PATH (bagian 3.5), atau buka terminal baru. |
| `✗ pip install gagal` dengan `Access is denied` / WinError 5 atau 32 (Windows) | Ada jendela CodeBoy lain yang masih memakai file library-nya. Tutup dulu, lalu ulangi `--setup`. |
| Muncul kode aneh seperti `←[32m`, atau prompt berantakan (Windows) | Jalankan di Windows Terminal, bukan jendela mintty Git Bash atau terminal lokal MobaXterm. |
| Windows: `irm: command not found` dan `iex: command not found` | Baris installer Windows diketik di terminal bash (MobaXterm, Git Bash, Cygwin). Buka PowerShell (tombol Windows, ketik `PowerShell`) lalu jalankan di sana. |
| Baris aktivitas `PowerShell(…)`, bukan `Bash(…)` (Windows) | Git for Windows belum terpasang: `winget install -e --id Git.Git`, lalu buka terminal baru. Git di lokasi lain: set `CLAUDE_CODE_GIT_BASH_PATH` ke `bash.exe`-nya. |
| `Mesin Claude Code (claude.exe) tidak ikut terpasang` (Windows ARM64) | Pakai Python versi x64, atau `irm https://claude.ai/install.ps1 \| iex`, lalu ulangi `--setup`. |

## 19. FAQ

**Berapa biayanya?**
Tergantung model dan panjang pekerjaan; Anthropic menghitungnya per token. Biaya per giliran dan total sesi selalu
tampil (di toolbar, di baris `✓ Selesai`, dan lewat `/cost`). Contoh di bagian 4 (Sonnet, 5 langkah) menghabiskan
sekitar $0.03. Batasi dengan `--budget`.

**Apakah memakai kuota langganan Claude Pro/Max?**
Tidak. CodeBoy hanya mau berjalan dengan `ANTHROPIC_API_KEY`; kalau terdeteksi sumber login lain, ia
berhenti.

**Ada versi GUI-nya?**
Ada: `codeboy --gui` membuka tampilan di browser, dengan fitur yang sama seperti di terminal (bagian 4.1).

**Apa bedanya dengan Claude Code resmi?**
Mesinnya sama. CodeBoy menambahkan tampilan berbahasa Inggris atau Indonesia, info biaya dan token yang live,
pemantauan tugas background di toolbar, dan pengaman API key. Sebaliknya, beberapa hal tidak tersedia: integrasi
IDE dan login langganan. Setelan tingkat user hanya dimuat dengan `--user-settings` (bagian 15).

**Apakah bisa di Windows?**
Bisa, di Windows 11 (bagian 2.3 dan 3.5). Git for Windows disarankan supaya Claude bisa memakai Bash. Lewat WSL
(Ubuntu) juga bisa; ikuti langkah Ubuntu.

**Di mana percakapan disimpan?**
Di `~/.claude/projects/`, dalam format Claude Code. Riwayat ketikanmu ada di `~/.claude-code-mini_history`.

## 20. Git: perubahan, commit, pull request, worktree

CodeBoy mencatat apa yang diubah tiap giliran (lewat git, tanpa menyentuh staging dan riwayat commit-mu;
file di `.gitignore` dilewati). Kalau ada file yang berubah, giliran itu ditutup dengan baris seperti:

```text
📝 2 file berubah +6 −1 · kalkulator.py, test_kalkulator.py · /diff turn untuk detail · /commit untuk commit
```

| Perintah | Fungsi |
|---|---|
| `/diff turn` | diff giliran terakhir saja |
| `/diff` | semua perubahan yang belum masuk commit |
| `/diff branch` | seluruh perubahan branch ini dibanding main/master |
| `/diff stat`, `/diff turn app.py` | hanya daftar file / hanya file tertentu |
| `/commit` | commit semua perubahan; pesan commit ditulis Claude (Haiku) dari diff, lalu kamu setujui (↑↓ + Enter), ubah, atau batalkan |
| `/commit <pesan>` | commit langsung dengan pesan itu |
| `/pr` | commit sisa perubahan, buat branch `ccm/<judul>` kalau masih di main, push, lalu `gh pr create` dengan judul & deskripsi dari Claude (butuh `gh` yang sudah login) |

Setelah `/pr` membuat branch baru dari main, **main lokal dikembalikan ke `origin/main`** (commit-nya sudah pindah ke
branch baru), jadi `git pull` berikutnya tetap bersih. Kalau branch itu **sudah punya pull request terbuka**, `/pr`
cukup mem-push commit baru ke PR tersebut.

Di folder yang sangat besar, kalau pencatatannya lebih dari 3 detik, baris di akhir giliran mati sendiri untuk sesi itu;
`/diff` tetap jalan. `CCMINI_NO_TURN_DIFF=1` mematikannya seterusnya.

**Sepasang mata kedua (`/autoreview`).** Setelah tiap giliran yang mengubah file, model kedua yang lebih murah (Haiku)
membaca diff-nya di latar dan menyebutkan bug nyata yang dilihatnya, atau mengatakan tidak ada. `/autoreview on` diingat,
`/autoreview now` meninjau giliran terakhir sekali saja. Ada sedikit biaya per giliran, jadi bawaannya mati.

**Pantau CI (`/pr watch`).** Memantau check pull request branch ini (atau `/pr watch 12` untuk PR nomor 12) setiap 30
detik. Kalau ada yang gagal, log kegagalannya dikirim ke Claude dengan permintaan untuk memperbaiki lalu push ke branch
yang sama (maksimal 3 kali, sekali per commit). Kalau semuanya hijau, kamu dapat notifikasi. Status CI tampil di
toolbar; `/pr watch stop` menghentikannya.

**Worktree.** `codeboy --worktree fitur-login` membuat salinan kerja terpisah di
`~/.local/share/claude-code-mini/worktrees/` dengan branch `ccm/fitur-login`, lalu memulai sesi di sana; folder kerja
utama tidak tersentuh. Perintah yang sama sekali lagi melanjutkan worktree itu.

| Perintah | Fungsi |
|---|---|
| `/worktree` | daftar worktree repo ini: utama dan buatan CodeBoy (nama, branch, bersih atau ±file) |
| `/worktree remove <nama>` | hapus worktree; kalau masih ada perubahan yang belum masuk commit, kamu ditanya dulu. Branch-nya tetap ada |
| `/worktree remove <nama> --force` | hapus tanpa bertanya |
| `/worktree prune` | bersihkan catatan worktree yang foldernya sudah hilang |

Worktree tempat sesi itu sendiri berjalan tidak bisa dihapus dari dalam sesinya.

**Aksi proyek.** Simpan perintah yang sering dipakai di `.codeboy.json` (format `t3.json` dari T3 Code juga
dibaca):

```json
{ "scripts": [
  { "name": "Setup", "command": "pip install -r requirements.txt", "runOnWorktreeCreate": true },
  { "name": "Test", "command": "pytest -q" } ] }
```

`/run` menampilkan daftarnya, `/run test` atau `/run 2` menjalankannya (output-nya ikut dikirim ke Claude). Aksi dengan
`runOnWorktreeCreate` jalan sekali saat worktree baru dibuat, setelah kamu setujui (bagian 22). Di GUI, aksinya ada di menu **▶ Aksi**, dan perubahannya
ada di panel **Perubahan** (tombol branch di bar atas, atau Ctrl+Shift+G).

## 21. Percakapan paralel (GUI dan terminal)

Di GUI, beberapa percakapan bisa jalan bersamaan, masing-masing dengan proses Claude sendiri. Saat Claude sedang
bekerja, **+ Baru** tidak menghentikannya, tapi menanyakan di mana percakapan baru dibuka:

- **Di folder yang sama**: cepat; cocok untuk bertanya, atau untuk tugas yang tidak mengubah file yang sama.
- **Di worktree terpisah**: percakapan baru mendapat folder dan branch sendiri (`ccm/paralel-…`), jadi kedua percakapan
  tidak saling menimpa file. Gabungkan hasilnya nanti dengan `/pr` atau `git merge`, lalu hapus dengan
  `/worktree remove`.

Mengklik percakapan lama di riwayat saat Claude bekerja juga membukanya berdampingan. Daftar **Sedang berjalan** di
sidebar menampilkan semua percakapan yang terbuka beserta statusnya (sedang bekerja, menunggu jawabanmu, siap, plus nama
worktree-nya), dan angka di tombol sidebar menunjukkan jumlahnya. ✕ menutup percakapan (prosesnya berhenti,
percakapannya tetap di riwayat). Maksimal 8 percakapan.

**Di terminal:** `/paralel <tugas>` menjalankan tugas lain bersamaan sebagai `codeboy -p` di latar (tambahkan
`--worktree` untuk folder & branch sendiri). Toolbar menampilkan `⧉ 1 paralel` selama berjalan dan memberi tahu saat
selesai; `/paralel` menampilkan daftarnya, `/paralel 2` hasilnya plus perintah `--resume` untuk melanjutkan percakapan
itu secara interaktif, `/paralel stop 2` menghentikannya. Di latar tidak ada yang bisa menjawab izin, jadi tugasnya
jalan di mode `acceptEdits` (edit file boleh; command hanya kalau aturan izinmu membolehkan). Biayanya tercatat di
dashboard biaya dan `/cost`, tidak di total sesi pada toolbar.

**Kalau salah satunya gagal** (foldernya dipindah, atau proses Claude-nya terus mati), hanya percakapan itu yang berhenti:
alasannya ditampilkan beserta tombol **Coba lagi**, dan percakapan lain tetap jalan. Pesannya yang belum terkirim kembali
ke kolom pesan.

**Tidak saling menimpa.** Kalau satu percakapan mengubah file yang sudah dibaca percakapan lain yang terbuka, percakapan
lain itu menampilkan pemberitahuan, dan Claude di sana diminta membaca ulang file itu bersama pesanmu berikutnya.

**Percakapan yang menganggur tidur.** Setelah 30 menit tanpa kegiatan, percakapan menghentikan proses Claude-nya supaya
memori lega. Ia bangun lagi, dengan semua yang diketahuinya, saat kamu mengirim pesan berikutnya (beberapa detik).
`CCMINI_HIBERNATE_MIN` mengatur menitnya; `0` mematikannya.

**Budget berlaku untuk semuanya.** `--budget 5` di GUI adalah batas *total* semua percakapan, termasuk yang sudah
ditutup. Bar bawah menampilkan `biaya percakapan ini · semua $…`. Begitu totalnya habis, giliran yang sedang jalan
dihentikan dan pesan baru ditolak.

## 22. Alat tambahan: batas biaya, notifikasi, pencarian, issue, antrean

**Batas biaya per hari dan per bulan.** `--budget` membatasi satu sesi; `/budget` membatasi hari dan bulan untuk
semua sesi di komputer ini:

```text
/budget day 5        maksimal $5 per hari
/budget month 50     maksimal $50 per bulan kalender
/budget              lihat batas yang dipasang dan pemakaiannya
/budget day off      lepas batas
```

Kamu diberi peringatan di 80%. Di 100%, giliran yang sedang jalan dihentikan setelah langkah yang sedang dikerjakan
(termasuk agent background), lalu pesan baru ditolak sampai hari atau bulan berikutnya, atau sampai batasnya kamu
naikkan; ketikanmu dikembalikan ke kolom pesan. Langkah yang melewati batas tetap dibayar, jadi totalnya bisa sedikit di
atas batas. Angkanya dari catatan biaya lokal, jadi sifatnya perkiraan, dan tagihan resmi ada di Anthropic Console. `CCMINI_BUDGET_DAY` dan
`CCMINI_BUDGET_MONTH` memasang batas yang sama lewat environment, cocok untuk skrip dan CI.

**Notifikasi ke ponsel.** `/notify` mengirim pesan singkat saat Claude selesai mengerjakan giliran yang lama, butuh
jawabanmu, atau batas biaya tercapai:

```text
/notify ntfy:topik-rahasiaku                    aplikasi ntfy gratis (langganan topik yang sama di ponsel)
/notify telegram:<token bot>/<chat id>          bot Telegram
/notify https://hooks.slack.com/services/...    Slack, Discord, atau URL webhook apa pun (menerima JSON)
/notify email:kamu@contoh.com                   e-mail, lewat server di CCMINI_SMTP_URL
/notify test                                    kirim satu sekarang
/notify off
```

Isinya hanya nama folder proyek, lama giliran, dan biayanya: tidak pernah prompt-mu atau jawaban Claude. Alamatnya
bersifat rahasia (siapa pun yang tahu topik ntfy bisa membacanya), jadi disimpan di file yang hanya bisa kamu baca dan
disamarkan di `--doctor --bundle`. `CCMINI_NOTIFY_URL` memasangnya lewat environment dan `CCMINI_NO_NOTIFY=1`
mematikannya.

E-mail butuh server mail, yang diberikan lewat environment supaya password-nya tidak masuk ke file CodeBoy:
`CCMINI_SMTP_URL=smtps://kamu%40gmail.com:app-password@smtp.gmail.com:465` (atau `smtp://…:587`, yang harus menawarkan
STARTTLS sebelum password dikirim). `CCMINI_SMTP_FROM` mengatur pengirimnya; bawaannya nama user itu.

**Cari percakapan lama dari isinya.** `/search bug login` menampilkan percakapan di folder ini yang memuat semua kata
itu, lengkap dengan barisnya; `/search --all bug login` mencari di semua folder proyek. Buka salah satunya dengan
`/resume`. Di GUI, ketik tiga huruf atau lebih di kotak cari sidebar: yang cocok di isi pesan muncul di bawah
**Di isi pesan**.

**Prompt siap pakai.** `/prompts` menampilkan daftarnya, `/prompts 2` (atau namanya) mengirim salah satunya, dan
`/prompts save review: Periksa perubahan terakhir, cari bug dan edge case` menyimpan milikmu sendiri
(`/prompts remove review` menghapusnya). Proyek bisa membawa prompt-nya sendiri di `.codeboy.json`:

```json
{ "prompts": [ { "name": "Catatan rilis", "prompt": "Tulis catatan rilis dari commit sejak tag terakhir.",
                 "description": "dari git log" } ] }
```

Di GUI, empat yang pertama tampil di layar awal di samping ide bawaan, dan semuanya ada di palet perintah.

**Kerjakan issue, tinjau pull request.** Dengan GitHub CLI (`gh`) yang sudah login:

| Perintah | Fungsinya |
|---|---|
| `/issue` | Daftar issue yang terbuka |
| `/issue 12` | Membuat branch `ccm/issue-12-<judul>` (kalau kamu sedang di branch utama) dan menyerahkan issue itu, beserta komentarnya, ke Claude sebagai tugas. `/pr` sesudahnya menambahkan `Closes #12` |
| `/pr review 34` | Claude meninjau pull request 34 (deskripsi, diff, komentar) dan melaporkan temuannya. Tanpa nomor: pull request branch ini |
| `/pr review post` | Mengirim tinjauan itu sebagai komentar di pull request, setelah teksnya kamu setujui |

**GitLab.** Kalau remote `origin` mengarah ke GitLab, `/pr`, `/pr watch`, `/pr review`, dan `/issue` memakai GitLab
CLI (`glab`) dan merge request. `CCMINI_FORGE=gitlab` (atau `github`) memaksa pilihannya, untuk server sendiri yang
alamatnya tidak memuat "gitlab". Dukungan GitLab diuji dengan tiruan `glab`, bukan dengan server GitLab sungguhan,
jadi tolong laporkan kalau ada yang berperilaku lain.

**Antrean tugas yang jalan tanpa ditunggui.** Tugas dijalankan satu per satu di latar, masing-masing sebagai proses
Claude sendiri, sementara kamu tetap bekerja:

```text
/queue add perbarui dependency lalu jalankan tes
/queue add tulis tes untuk parser
/queue load tugas.txt        satu tugas per baris; baris kosong dan komentar # dilewati
/queue run                   mulai (tambahkan --worktree supaya tiap tugas punya worktree sendiri)
/queue                       yang menunggu, berjalan, dan selesai, beserta biayanya
/queue stop · /queue clear
```

Tanpa sesi sama sekali: `codeboy --queue tugas.txt` menjalankan tiap baris sebagai `-p` dan keluar dengan
kode 0 kalau semuanya berhasil. Tugas di antrean tidak bisa bertanya, jadi jalan dalam mode `acceptEdits` kecuali kamu
memberi `--mode` lain; batas harian dan bulanan tetap berlaku.

**Bandingkan dua model untuk satu tugas.** `/compare sonnet opus perbaiki tes login yang kadang gagal` menjalankan
tugas itu dua kali, tiap model di worktree sendiri. `/compare` menampilkan kedua hasil berdampingan (waktu, biaya, file
yang berubah), `/compare diff 2` menampilkan perubahan milik yang kedua, dan `/compare pick 2` membawa versi itu ke
foldermu. Kedua proses sama-sama berbiaya.

**Server MCP.** `/mcp` menampilkan server proyek dan statusnya.
`/mcp add docs https://example.com/mcp` atau `/mcp add files npx -y @modelcontextprotocol/server-filesystem .`
menuliskannya ke `.mcp.json` (dimuat mulai percakapan berikutnya), `/mcp remove docs` menghapusnya, dan
`/mcp off docs`, `/mcp on docs`, `/mcp reconnect docs` langsung bekerja pada server yang sedang jalan.

**Ekspor sebagai halaman web.** `/export catatan.html` menyimpan percakapan sebagai satu file HTML mandiri yang bisa
dibuka di browser mana pun dan rapi saat dicetak; `/export catatan.md` tetap Markdown.

**Command setup dikonfirmasi dulu.** Aksi dengan `"runOnWorktreeCreate": true` berasal dari file di dalam repo, jadi
sebelum dijalankan di worktree baru, command-nya ditampilkan dan kamu ditanya: jalankan dan jangan tanya lagi untuk
repo ini, jalankan kali ini saja, atau jangan jalankan. Kamu ditanya lagi kalau command-nya berubah. Kalau tidak ada
yang bisa ditanya (`-p`, `--queue`), command itu tidak dijalankan. `CCMINI_TRUST_SETUP=1` melewati pertanyaannya, untuk
otomasi di repo yang kamu percaya.

**Catatan biaya tetap kecil.** `usage.jsonl` dipangkas otomatis begitu melewati 2 MB: entri yang lebih tua dari 400
hari dibuang dulu. Jumlah token juga dicatat, jadi `/cost` dan dashboard GUI menunjukkan berapa banyak input
yang dibaca dari cache prompt dan kira-kira penghematannya.

**Tambahan di GUI.**

- **Palet perintah**: Ctrl+K (⌘K di Mac) membuka kotak cari untuk semuanya: aksi, perintah slash, percakapan,
  prompt simpanan, aksi proyek, tema. **Buka file…**, **Ganti proyek…**, dan **Kerjakan issue…** berlanjut di kotak
  yang sama. Ada juga di menu **⋯**.
- **Terima atau tolak perubahan**: di panel **Perubahan**, tiap file punya kotak centang, ikon mata (buka file), dan
  tombol buang, dan tiap potongan diff (hunk) punya tombol **Buang** sendiri. **Commit** hanya meng-commit file yang
  dicentang. Membuang mengembalikan file seperti semula dan tidak bisa dibatalkan; berlaku di tab **Giliran terakhir**
  dan **Belum masuk commit**.
- **Penampil file**: klik nama file di jawaban Claude (misalnya `src/app.py:42`) untuk membaca file itu dengan nomor
  baris, langsung di baris tersebut. Klik nomor baris untuk merujuknya di pesan. Hanya file di dalam folder proyek
  yang bisa dibuka.
- **File Markdown dan PDF**: file `.md` dibuka dalam bentuk jadi, dengan tombol untuk melihat sumbernya; `.pdf` dibuka
  dengan penampil bawaan browser.
- **Rumus, diagram, dan pratinjau HTML**: `$E=mc^2$` dan `$$…$$` di jawaban digambar sebagai rumus, blok ` ```mermaid `
  sebagai diagram, dan blok ` ```html ` mendapat tombol **Pratinjau** yang menampilkan halamannya di bingkai tertutup tanpa
  akses jaringan. Library rumus dan diagramnya (KaTeX dan Mermaid) diunduh sekali saat kamu memasang atau update, jadi
  ini jalan tanpa internet. Kalau unduhan itu gagal, GUI mencobanya lagi saat ada jawaban yang membutuhkannya, dan
  menampilkan kodenya sampai saat itu.
- **Nomor baris lewat keyboard**: di diff atau penampil file, Tab ke nomor baris, pindah dengan ↑/↓ (Page Up/Down,
  Home, End), lalu Enter untuk merujuk baris itu.
- **Input suara**: tombol mikrofon mendikte ke kolom pesan, dalam bahasa antarmuka. Yang dipakai adalah pengenalan
  suara milik browser (Chrome, Edge, Safari), yang bisa mengirim audionya ke server pembuat browser (Chrome
  mengirimnya ke Google), dan butuh `localhost` atau https. Tombolnya disembunyikan kalau browser tidak mendukung.
- **Ganti proyek, sematkan percakapan**: **⋯ → Ganti proyek** membuka percakapan baru di folder lain yang pernah
  kamu pakai (atau path yang kamu ketik) tanpa menghentikan yang lain. Bintang pada percakapan di sidebar
  menyematkannya di atas.
- **Server MCP** dan **Buka di ponsel** di menu **⋯**: tambah, matikan, atau hapus server MCP; dan dengan `--host`,
  kode QR alamatnya untuk dipindai ponsel. Kode QR yang sama dicetak di terminal saat mulai (`CCMINI_NO_QR=1`
  mematikannya).

---

## 23. Lampiran

### A. Opsi baris perintah

```text
usage: codeboy [-h] [--model MODEL]
                        [--mode {default,acceptEdits,plan,auto,bypassPermissions,dontAsk}]
                        [--effort {low,medium,high,xhigh,max,auto}] [--budget BUDGET]
                        [--on-limit {otomatis,manual,tanya}] [--lang {en,id}] [--yolo]
                        [--no-guard] [-c] [-r [SESSION_ID]] [-p PROMPT] [--queue FILE]
                        [--output-format {text,json}] [--buffer-mb BUFFER_MB] [--setup]
                        [--update] [--rollback [VERSI]] [--backup [FILE]]
                        [--restore FILE] [--map LAMA=BARU] [--set-key] [--doctor]
                        [--bundle] [--user-settings] [--version] [--app] [--remove-app]
                        [--gui] [--port PORT] [--no-browser] [--host ALAMAT]
                        [--allow-host NAMA] [-w [NAMA]]
                        [repo]
```

| Opsi | Fungsi |
|---|---|
| `repo` | folder proyek (bawaan: folder sekarang) |
| `--model MODEL` | model atau alias `opus`/`sonnet`/`haiku`/`fable`, atau versi lama seperti `opus-5.5` (bawaan: pilihan terakhirmu, awalnya `claude-opus-5-6`) |
| `--mode MODE` | mode izin awal (bawaan: pilihan terakhirmu, awalnya `acceptEdits`) |
| `--effort LEVEL` | `low`, `medium`, `high`, `xhigh`, `max`, atau `auto` untuk bawaan model (bawaan: pilihan terakhirmu, awalnya `auto`) |
| `--budget USD` | batas biaya, misalnya `5` (di GUI: total semua percakapan, bagian 21) |
| `--on-limit otomatis\|manual\|tanya` | kalau kena limit API: lanjut otomatis saat reset, manual, atau tanya (bagian 8.5) |
| `--yolo` | semua tool tanpa tanya (`bypassPermissions`), kecuali yang ditangkap penjaga |
| `--no-guard` | jangan bertanya sebelum command berbahaya, untuk jalan ini (bagian 6.8) |
| `-c`, `--continue` | lanjutkan percakapan terakhir |
| `-r`, `--resume [ID]` | lanjutkan percakapan lama (tanpa ID: pilih dari daftar) |
| `-p`, `--print PROMPT` | sekali jalan lalu keluar (exit code di bagian 13); `-p -` = prompt dari pipe |
| `--output-format json` | mode `-p`: hasil sebagai satu objek JSON di stdout (bagian 13) |
| `--buffer-mb MB` | batas ukuran output tool (bawaan: 64) |
| `--setup` | pasang/update library dan perintah `codeboy` |
| `--update` | pasang rilis terbaru dari GitHub, lalu perbarui library (bagian 17) |
| `--rollback [VERSI]` | kembali ke versi sebelum update terakhir, atau ke satu rilis (bagian 17) |
| `--backup [FILE]` | simpan setelan, prompt simpanan, dan percakapan dalam satu file, tanpa API key (bagian 17.2) |
| `--restore FILE` | kembalikan sebuah backup, juga di komputer lain; isinya ditampilkan dan ditanya dulu (bagian 17.2) |
| `--map LAMA=BARU` | dengan `--restore`: percakapan folder LAMA menjadi milik folder BARU di sini (bagian 17.2) |
| `--set-key` | simpan atau ganti API key; dicek dulu ke Anthropic, tidak tampil di layar (bagian 17.1) |
| `--doctor` | periksa instalasi dari ujung ke ujung dan tunjukkan cara memperbaikinya (bagian 18) |
| `--doctor --bundle` | sama, lalu simpan hasilnya + log ke file zip untuk laporan bug (bagian 18) |
| `--user-settings` | muat juga setelan user dari `~/.claude` (skill, agent, perintah, hook, MCP, `CLAUDE.md`; bagian 15) |
| `--lang en\|id` | bahasa tampilan untuk jalan ini (bagian 3.6) |
| `--version` | versi CodeBoy, SDK, dan Claude Code |
| `--gui` | buka tampilan GUI di browser (bagian 4.1) |
| `--app` | pilih folder lewat jendela dulu; yang dijalankan ikon aplikasi (bagian 3.7) |
| `--remove-app` | hapus ikon aplikasi (bagian 3.7) |
| `--port PORT` | port GUI (bawaan: 8765; kalau terpakai, dipilih port berikutnya) |
| `--no-browser` | GUI: jangan buka browser otomatis (mis. di server, bagian 16.1) |
| `--host ALAMAT` | GUI: bisa dibuka dari HP/komputer lain: `tailscale`, IP, atau `0.0.0.0` (bagian 16.2) |
| `--allow-host NAMA` | GUI dengan `--host`: nama host tambahan yang diterima |
| `-w`, `--worktree [NAMA]` | kerjakan di git worktree terpisah, branch `ccm/NAMA` (bagian 20) |
| `--queue FILE` | jalankan tiap baris FILE sebagai tugas sekali jalan, satu per satu (bagian 22) |

### B. Perintah di dalam sesi

| Perintah | Fungsi |
|---|---|
| `/help [perintah\|keys]` (atau `?`) | semua perintah dan tombol; `/help diff` menjelaskan satu perintah, `/help keys` hanya tombolnya |
| `/status` | info sesi: model, mode, folder, session ID, auth, versi Claude Code, background, goal, biaya |
| `/cost` | total biaya sesi, plus hari ini / 7 hari / 30 hari |
| `/context` | pemakaian context window |
| `/model [alias atau ID]` | pilih model dari daftar + harga, atau langsung ganti |
| `/effort [level]` | pilih atau ganti effort: low, medium, high, xhigh, max, auto (bagian 10) |
| `/export [file]` | simpan percakapan ke file Markdown, atau halaman web kalau namanya berakhiran `.html` (bagian 9 dan 22) |
| `/mode [nama]` | pilih atau ganti mode izin |
| `/allow` / `/allow reset` | lihat izin / hapus izin sesi |
| `/permissions` / `/permissions hapus N` | aturan izin tersimpan, bernomor / cabut aturan nomor N (bagian 6.6) |
| `/add-dir [folder]` | izinkan Claude bekerja di folder lain juga, sampai sesi ditutup (bagian 6.6) |
| `/rename [judul]` | lihat atau ganti nama percakapan ini |
| `/language [en\|id]` (alias `/bahasa`, `/lang`) | pilih atau ganti bahasa tampilan; diingat untuk terminal dan GUI masing-masing (bagian 3.6) |
| `/memory` / `/memory edit [N]` / `/memory add <catatan>` | file memori yang dibaca Claude / buka di editor / tambah catatan (bagian 7.3) |
| `/statusline [command\|off]` | baris status buatanmu di bawah prompt (bagian 5.3) |
| `/vim [on\|off]` | mode vim di kolom ketik (bagian 5.3) |
| `/tasks` / `/tasks <no>` / `/tasks log` | daftar tugas background / detail / log on-off |
| `/stop <no>` / `/stop all` | hentikan tugas background (alias `/kill`) |
| `/goal [kondisi]` / `/goal clear` | set goal atau lihat status / batalkan goal |
| `/copy` / `/copy N` | salin jawaban terakhir Claude / blok kode nomor N (bagian 7.5) |
| `/resume` / `/resume ID` | lanjutkan percakapan lama di folder ini / langsung ke percakapan ID itu |
| `/rewind` | kembalikan file ke kondisi sebelum prompt tertentu |
| `/edit` | edit pesan lama: percakapan (dan file) kembali ke sebelum pesan itu (bagian 9) |
| `/pr watch [nomor\|stop]` | pantau CI pull request; kalau gagal, Claude memperbaikinya (bagian 20) |
| `/diff [turn\|branch\|stat] [file]` | lihat perubahan (bagian 20) |
| `/commit [pesan]` | commit semua perubahan; tanpa pesan = ditulis Claude |
| `/pr` | push + pull request GitHub (butuh `gh`) |
| `/run [nama\|nomor]` | daftar / jalankan aksi proyek |
| `/worktree [remove <nama>\|prune]` | daftar / hapus / bersihkan worktree |
| `/limit [otomatis\|manual\|tanya\|batal\|sekarang]` | apa yang terjadi saat kena limit API (bagian 8.5) |
| `/paralel <tugas>` / `/paralel` / `/paralel 2` | tugas lain di latar / daftar / hasil (alias `/parallel`; bagian 21) |
| `/budget [day\|month <jumlah\|off>]` | batas biaya harian dan bulanan (bagian 22) |
| `/notify [<alamat>\|test\|off]` | notifikasi ke ponsel (bagian 22) |
| `/search [--all] <kata>` | cari percakapan lama dari isinya (bagian 22) |
| `/prompts [nama\|nomor]` / `/prompts save <nama>: <teks>` | prompt siap pakai (bagian 22) |
| `/issue [nomor]` | issue terbuka / kerjakan salah satunya di branch sendiri (bagian 22) |
| `/pr review [nomor]` / `/pr review post` | Claude meninjau pull request / kirim tinjauannya (bagian 22) |
| `/queue [add <tugas>\|load <file>\|run\|stop\|clear]` | tugas dijalankan satu per satu di latar (bagian 22) |
| `/compare <model> <model> <tugas>` / `/compare diff <n>` / `/compare pick <n>` | satu tugas, dua model (bagian 22) |
| `/mcp [add\|remove\|on\|off\|reconnect] …` | server MCP dan statusnya (bagian 22) |
| `/clear` (alias `/new`) | mulai percakapan baru |
| `/fork` | lanjut di salinan percakapan ini (bagian 9) |
| `/btw <pertanyaan>` | pertanyaan sampingan selagi Claude terus bekerja (bagian 8.6) |
| `/catchup` | apa yang terjadi di tempat lain sejak terakhir kamu lihat (bagian 8.6) |
| `/poke [on\|off]` | dorong Claude kalau berhenti saat todo belum selesai (bagian 8.6) |
| `/guard [on\|off]` | bertanya sebelum command berbahaya (bagian 6.8) |
| `/autoreview [on\|off\|now]` | model kedua meninjau perubahan tiap giliran (bagian 20) |
| `/wrapped [year\|all] [save]` | ringkasan pemakaianmu (bagian 10) |
| `/speak [on\|off]` | GUI: bacakan setiap jawaban |
| `/exit` (atau `/quit`) | keluar |

### C. Tombol

| Tombol | Fungsi |
|---|---|
| Enter | kirim pesan; saat Claude bekerja = pesan susulan (dibaca setelah langkah ini), `/perintah` dan `!command` antre |
| `\` + Enter, Alt+Enter | baris baru (Windows Terminal: hanya `\` + Enter) |
| Tab | lengkapi `/perintah` dan `@path` |
| Ctrl+V (Windows Terminal: Alt+V) | tempel gambar dari clipboard sebagai lampiran (bagian 7.2) |
| ↑ / ↓ | riwayat pesan; ↑ di kolom kosong saat ada antrean = ambil kembali antrean |
| Shift+Tab | ganti mode izin |
| ↑ / ↓ lalu Enter | di panel izin, rencana, dan pertanyaan Claude: pindah pilihan lalu pilih; Spasi = centang di pilihan ganda |
| Esc | hentikan Claude, atau tutup menu pelengkapan |
| Ctrl+C | hentikan Claude; di prompt tekan 2x untuk keluar; di pertanyaan = batal |
| Ctrl+D | keluar (saat Claude bekerja: tanya dulu) |
| Esc (mode vim) | di INSERT: ke mode NORMAL; di NORMAL: hentikan Claude (bagian 5.3) |

### D. File dan folder

| Lokasi | Isi |
|---|---|
| `~/.local/bin/codeboy` | perintah peluncur |
| `~/.local/share/claude-code-mini/claude-code-mini.py` | salinan script yang dijalankan |
| `~/.local/share/claude-code-mini/venv/`, `venv-2/`, … | library: claude-agent-sdk (dengan mesin Claude Code), rich, prompt_toolkit. Satu folder untuk versi yang terpasang, satu untuk versi sebelumnya |
| `~/.local/share/claude-code-mini/venvs.json` | folder mana yang dipakai versi mana |
| `~/.local/share/claude-code-mini/uploads/` | lampiran dari GUI (dihapus otomatis setelah 14 hari) |
| `~/.local/share/claude-code-mini/update-check.json` | hasil pengecekan versi terakhir |
| `~/.local/share/claude-code-mini/update.log`, `update.lock` | keluaran update terakhir dari GUI; mencegah dua update berjalan bersamaan |
| `~/.local/share/claude-code-mini/lib/` | KaTeX dan Mermaid, untuk rumus dan diagram tanpa internet |
| `~/.local/share/claude-code-mini/backup-tmp/` | backup yang sedang diunduh atau diunggah lewat browser (dihapus setelah sehari) |
| `~/.local/share/claude-code-mini/previous/` | versi sebelum update terakhir, untuk `--rollback` (bagian 17) |
| `~/.local/share/claude-code-mini/usage.jsonl` | catatan biaya per giliran untuk `/cost` (waktu, biaya, token, model, folder) |
| `~/.local/share/claude-code-mini/logs/` | log kejadian (tanpa isi pesan; API key disensor) untuk melacak masalah (bagian 18) |
| `~/.config/claude-code-mini/config.json` | bahasa tampilan pilihanmu, untuk terminal dan GUI (bagian 3.6) |
| `~/.config/claude-code-mini/prefs.json` | pilihan yang diingat: model, effort, mode, `/limit`, `/budget`, `/notify`, `/prompts`, `/guard`, `/statusline`, percakapan yang disematkan, … (hanya bisa dibaca akunmu) |
| `~/.local/share/claude-code-mini/worktrees/` | worktree dari `--worktree` dan percakapan paralel (bagian 20) |
| `<proyek>/.codeboy.json` | aksi, prompt, dan daftar penjaga milik proyek (bagian 15) |
| `~/.config/claude-code-mini/api_key` | API key (macOS/Linux; hanya bisa dibaca akunmu) |
| `~/.config/claude-code-mini/rotated_keys` | sidik jari SHA-256 key lama yang sudah diganti (bukan key-nya) |
| `~/.claude-code-mini_history` | riwayat ketikan |
| `~/.claude/projects/` | percakapan (format Claude Code) |
| `<proyek>/CLAUDE.md`, `<proyek>/.claude/` | pengaturan proyek (bagian 15) |

Kalau `XDG_DATA_HOME` di-set, folder data pindah ke `$XDG_DATA_HOME/codeboy`. Di Windows, `~` adalah
`%USERPROFILE%` (mis. `C:\Users\budi`) dan perintahnya `codeboy.exe`.

### E. Environment variable

| Variabel | Fungsi |
|---|---|
| `ANTHROPIC_API_KEY` | API key (wajib) |
| `CCMINI_LANG=id` | bahasa tampilan (`en` atau `id`); juga dipakai installer (bagian 3.6) |
| `CCMINI_NO_APP=1` | `--setup` / installer tidak memasang ikon aplikasi (bagian 3.7); di Windows, `CCMINI_NO_DESKTOP_ICON=1` hanya meniadakan yang di desktop |
| `CCMINI_PROGRESS`, `CCMINI_WINDOW_PID` | diisi oleh aplikasi dengan jendela sendiri (bagian 3.8): menampilkan kemajuan unduhan, dan menutup diri kalau jendela itu sudah tidak ada |
| `CCMINI_NO_CAFFEINATE=1` | macOS/Windows: jangan cegah komputer tidur |
| `CCMINI_NO_BELL=1` | jangan bunyikan bel terminal saat Claude selesai / bertanya (bagian 8.4) |
| `CCMINI_ON_LIMIT=otomatis` | pilihan bawaan saat kena limit API: `otomatis`, `manual`, atau `tanya` (bagian 8.5) |
| `CCMINI_BG_TIMEOUT` | mode `-p`: batas menunggu tugas background, dalam detik (bawaan 1800; `0` = tanpa batas) |
| `CCMINI_NO_UPDATE_CHECK=1` | jangan cek versi baru di GitHub (bagian 17) |
| `CCMINI_USER_SETTINGS=1` | sama dengan `--user-settings`: muat juga setelan dari `~/.claude` (bagian 15) |
| `CCMINI_NO_LOG=1` | jangan tulis log ke file (bagian 18); `CCMINI_LOG_DIR` memindahkan foldernya |
| `CLAUDE_CODE_GIT_BASH_PATH` | Windows: lokasi `bash.exe` kalau Git for Windows terpasang di tempat yang tidak biasa |
| `IS_SANDBOX=1` | izinkan mode YOLO sebagai root (hanya untuk container/VM sekali pakai) |
| `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP` | batas penolakan beruntun `/goal` (bawaan Claude Code: 8) |
| `XDG_DATA_HOME` | lokasi folder data (bawaan: `~/.local/share`) |
| `CCMINI_GUARD=off` | jangan bertanya sebelum command berbahaya (bagian 6.8) |
| `CCMINI_AUTOREVIEW=on` | tinjau perubahan tiap giliran, atau tidak pernah dengan `off`, apa pun pilihan `/autoreview` (bagian 20) |
| `CCMINI_NO_CACHE_NOTICE=1` | jangan beri tahu saat cache prompt sudah dingin (bagian 10) |
| `CCMINI_HIBERNATE_MIN=30` | GUI: menit sampai percakapan yang menganggur tidur; `0` = tidak pernah (bagian 21) |
| `CCMINI_LIMIT_WAIT=60` | detik menunggu setelah rate limit yang tidak menyebut jam reset (bagian 8.5) |
| `CCMINI_CLIPBOARD=osc52` | menyalin lewat terminal, bukan clipboard sistem; `none` = hanya cetak teksnya (bagian 7.5) |
| `CLAUDE_CODE_ENABLE_TODO_TOOLS=0` | jangan tawarkan alat rencana (daftar tugas) kepada Claude. Mesin Claude Code sendiri mematikannya untuk model terbaru; CodeBoy menyalakannya dan memberi tahu Claude kapan rencana berguna (tidak dengan `-p`) |
| `CCMINI_NO_ARROWS=1` | pakai prompt ketik biasa, tanpa menu panah |
| `CCMINI_NO_TURN_DIFF=1` | matikan ringkasan perubahan per giliran (bagian 20) |
| `CCMINI_BUDGET_DAY`, `CCMINI_BUDGET_MONTH` | batas biaya harian dan bulanan dalam dolar (bagian 22) |
| `CCMINI_NOTIFY_URL` | tujuan notifikasi ponsel; `CCMINI_NO_NOTIFY=1` mematikannya (bagian 22) |
| `CCMINI_SMTP_URL`, `CCMINI_SMTP_FROM` | server mail dan pengirim untuk notifikasi lewat e-mail (bagian 22) |
| `CCMINI_FORGE=gitlab` | pakai GitLab (`glab`) atau `github` (`gh`) untuk `/pr` dan `/issue`, apa pun bentuk remote-nya |
| `CCMINI_TRUST_SETUP=1` | jalankan command `runOnWorktreeCreate` tanpa bertanya (bagian 22) |
| `CCMINI_NO_QR=1` | jangan cetak kode QR di terminal saat `--gui --host` |

Untuk installer dan `--update`:

| Variabel | Fungsi |
|---|---|
| `CCMINI_REF` | rilis yang dipasang, mis. `v1.7.0` (bawaan: yang terbaru). Branch atau commit, mis. `main`, juga bisa; untuk itu tidak ada checksum |
| `CCMINI_REPO` | repositori GitHub sumbernya, untuk fork (bawaan: `imransetiadi/claude-code-mini`) |
| `CCMINI_GITHUB` | server lain dengan alamat yang sama seperti github.com, mis. mirror di kantormu; API-nya diharapkan ada di `/api` |
| `CCMINI_PYTHON` | hanya installer: Python yang dipakai (path lengkap), tanpa mencari |
| `CCMINI_NEW_KEY=1` | hanya installer: tanyakan API key walaupun sudah ada yang tersimpan |
| `CCMINI_SOURCE` | hanya installer: pasang `claude-code-mini.py` lokal ini, tidak mengunduh |

## Lisensi

CodeBoy dirilis dengan [Apache License 2.0](../LICENSE).

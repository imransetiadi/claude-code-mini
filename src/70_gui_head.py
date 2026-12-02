# ---------- GUI (--gui): tampilan web lokal di browser ----------
# Server lokal (Starlette + uvicorn, sudah ikut terpasang bersama claude-agent-sdk) di 127.0.0.1. Logika giliran, izin,
# goal, tugas background, dan pesan susulan memakai UI yang sama dengan terminal; WebUI cuma mengganti tampilannya.
# Keamanan: semua request harus membawa token acak (dicetak di terminal), Host/Origin harus loopback, dan API hanya
# menerima header X-CCMini-Token, jadi halaman web lain tidak bisa menyuruh Claude menjalankan apa pun.
GUI_PORT = 8765
GUI_WIDTH = 100  # lebar (kolom) output rich yang dikirim ke browser

GUI_SHORTCUTS_TEXT = """\
[bold]Di GUI:[/]
  [cyan]Enter[/] kirim · [cyan]Shift+Enter[/] baris baru · [cyan]Esc[/] hentikan Claude · [cyan]Shift+Tab[/] ganti mode izin
  [cyan]![/][dim]command[/], [cyan]@[/][dim]path[/], [cyan]#[/][dim] catatan[/], /perintah: sama seperti di terminal ([cyan]Tab[/] melengkapi / dan @)
  Saat Claude bekerja: pesan biasa dibaca Claude setelah langkah ini; /perintah, !command, # catatan antre
  (↑ di kolom kosong = pesan terakhir) · pertanyaan izin: klik tombolnya atau tekan 1/2/3
[bold]Salin:[/] tombol salin di pojok blok kode, di jawaban Claude dan di kartu command (Bash) · atau ketik
  [cyan]/copy[/] (jawaban terakhir) / [cyan]/copy 2[/] (blok kode nomor 2)
[bold]Riwayat:[/] daftar percakapan di folder ini ada di sidebar kiri; klik salah satunya untuk melanjutkan ·
  [cyan]+ Baru[/] = percakapan baru · kotak cari di atas daftar · ✎ ganti nama · 🗑 hapus (arahkan kursor ke item) ·
  sembunyikan/tampilkan: tombol panel di kiri atas, Riwayat, atau [cyan]Ctrl+B[/] (⌘B di Mac)
[bold]Lampiran:[/] tombol 📎, seret file ke halaman, atau tempel gambar ([cyan]Ctrl+V[/]); Claude membacanya dengan Read
[bold]Notifikasi:[/] tombol 🔔 di bawah: bunyi + notifikasi saat Claude selesai atau minta izin selagi tab ini tidak dilihat
[bold]Claude bertanya:[/] klik pilihannya (tombol 1-9), ketik jawaban sendiri di Lainnya, atau Biarkan Claude memutuskan
[bold]Tema:[/] tombol bulan/matahari di bar atas: gelap, terang, atau ikuti sistem · gambar di pesan bisa diklik untuk diperbesar
[bold]Effort:[/] pilihan Effort di bar bawah (atau [cyan]/effort high[/]) · [cyan]/export[/] simpan percakapan ke file Markdown
[bold]Tugas background:[/] progres tampil di bawah · [cyan]/tasks[/] detail & log · [cyan]/stop 2[/] hentikan
[bold]Goal:[/] [cyan]/goal[/] [dim]kondisi[/] kerja terus sampai terpenuhi · [cyan]/goal[/] status · [cyan]/goal clear[/] batal
[bold]Perubahan (git):[/] tombol ⎇ branch di bar atas atau [cyan]Ctrl+Shift+G[/]: diff giliran terakhir / belum masuk commit / branch ·
  klik nomor baris untuk merujuknya di pesan · tombol Commit (pesan ditulis Claude) dan Buat PR · kartu "N file berubah" tiap giliran
[bold]Percakapan paralel:[/] [cyan]+ Baru[/] atau klik riwayat saat Claude masih bekerja = percakapan baru di sebelahnya, yang
  sedang jalan tidak dihentikan · pindah lewat daftar [cyan]Sedang berjalan[/] di sidebar (angka di tombol Riwayat) · ✕ = tutup
[bold]Aksi proyek:[/] tombol ▶ Aksi di bar bawah (script dari .claude-code-mini.json / t3.json) atau [cyan]/run[/]
[bold]Tempelan panjang:[/] teks ≥ 32 KB otomatis jadi lampiran .txt · [cyan]Ctrl+Shift+V[/] = tempel langsung
"""


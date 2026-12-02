# ---------- GUI (--gui): tampilan web lokal di browser ----------
# Server lokal (Starlette + uvicorn, sudah ikut terpasang bersama claude-agent-sdk) di 127.0.0.1. Logika giliran, izin,
# goal, tugas background, dan pesan susulan memakai UI yang sama dengan terminal; WebUI cuma mengganti tampilannya.
# Keamanan: semua request harus membawa token acak (dicetak di terminal), Host/Origin harus loopback, dan API hanya
# menerima header X-CCMini-Token, jadi halaman web lain tidak bisa menyuruh Claude menjalankan apa pun.
GUI_PORT = 8765
GUI_WIDTH = 100  # lebar (kolom) output rich yang dikirim ke browser


@localized
def _gui_shortcuts_text() -> None:
    global GUI_SHORTCUTS_TEXT
    GUI_SHORTCUTS_TEXT = T("""\
[bold]In the GUI:[/]
  [cyan]Enter[/] send · [cyan]Shift+Enter[/] new line · [cyan]Esc[/] stop Claude · [cyan]Shift+Tab[/] switch permission mode
  [cyan]![/][dim]command[/], [cyan]@[/][dim]path[/], [cyan]#[/][dim] note[/], /command: same as in the terminal ([cyan]Tab[/] completes / and @)
  While Claude works: plain messages are read after the current step; /commands, !commands, # notes are queued
  (↑ in an empty box = last message) · permission prompts: click a button or press 1/2/3
[bold]Copy:[/] copy buttons on code blocks, on Claude's answers and on command (Bash) cards · or type
  [cyan]/copy[/] (last answer) / [cyan]/copy 2[/] (code block number 2)
[bold]History:[/] conversations in this folder are listed in the left sidebar; click one to continue it ·
  [cyan]+ New[/] = new conversation · search box above the list · ✎ rename · 🗑 delete (hover an item) ·
  hide/show: the panel button at the top left, or [cyan]Ctrl+B[/] (⌘B on Mac)
[bold]Attachments:[/] the 📎 button, drag files onto the page, or paste an image ([cyan]Ctrl+V[/]); Claude reads them with Read
[bold]Notifications:[/] the 🔔 button at the bottom: a sound + notification when Claude finishes or asks for permission while this tab is in the background
[bold]Claude asks:[/] click an option (keys 1-9), type your own answer under Other, or Let Claude decide
[bold]Theme:[/] the moon/sun button in the top bar: dark, light, or follow the system · images in messages can be clicked to enlarge
[bold]Effort:[/] the Effort setting in the bottom bar (or [cyan]/effort high[/]) · [cyan]/export[/] saves the conversation to a Markdown file
[bold]Background tasks:[/] progress shows at the bottom · [cyan]/tasks[/] details & logs · [cyan]/stop 2[/] stop one
[bold]Goal:[/] [cyan]/goal[/] [dim]condition[/] keeps working until it is met · [cyan]/goal[/] status · [cyan]/goal clear[/] cancel
[bold]Changes (git):[/] the ⎇ branch button in the top bar or [cyan]Ctrl+Shift+G[/]: diff of the last turn / uncommitted / branch ·
  click a line number to reference it in your message · Commit button (Claude writes the message) and Create PR · an "N files changed" card after each turn
[bold]Parallel conversations:[/] [cyan]+ New[/] or clicking history while Claude is still working = a new conversation next to it; the
  running one is not stopped · switch via the [cyan]Running[/] list in the sidebar (the number on the sidebar button) · ✕ = close
[bold]Project actions:[/] the ▶ Actions button in the bottom bar (scripts from .claude-code-mini.json / t3.json) or [cyan]/run[/]
[bold]Long pastes:[/] text ≥ 32 KB becomes a .txt attachment automatically · [cyan]Ctrl+Shift+V[/] = paste inline
""", """\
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
""")



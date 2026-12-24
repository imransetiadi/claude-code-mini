# ---------- GUI (--gui): tampilan web lokal di browser ----------
# Server lokal (Starlette + uvicorn, sudah ikut terpasang bersama claude-agent-sdk) di 127.0.0.1. Logika giliran, izin,
# goal, tugas background, dan pesan susulan memakai UI yang sama dengan terminal; WebUI cuma mengganti tampilannya.
# Keamanan: semua request harus membawa token acak (dicetak di terminal), Host/Origin harus loopback, dan API hanya
# menerima header X-CCMini-Token, jadi halaman web lain tidak bisa menyuruh Claude menjalankan apa pun.
GUI_PORT = 8765
GUI_WIDTH = 100  # lebar (kolom) output rich yang dikirim ke browser


@localized
def _gui_shortcuts_text() -> None:
    # The Help window of the page (/help): [(title, [(keys, what they do)])]. Keys apart with " · " are drawn as keys.
    global GUI_HELP
    GUI_HELP = [
        (T("In the message box", "Di kotak pesan"), [
            ("Enter", T("send", "kirim")),
            ("Shift+Enter", T("new line", "baris baru")),
            ("Esc", T("stop Claude", "hentikan Claude")),
            ("Shift+Tab", T("next permission mode", "mode izin berikutnya")),
            ("↑", T("your last message, in an empty box", "pesan terakhirmu, di kotak yang kosong")),
            ("/", T("a command; Tab completes it", "perintah; Tab untuk melengkapi")),
            ("@", T("a file or folder of the project", "file atau folder proyek")),
            ("!", T("run a shell command yourself; its output goes into Claude's context",
                    "jalankan command shell sendiri; outputnya masuk konteks Claude")),
            ("#", T("save a note to the project's memory (CLAUDE.md)", "simpan catatan ke memori proyek (CLAUDE.md)")),
            ("Ctrl+Shift+V", T("paste a long text into the box; otherwise 32 KB and more becomes a .txt attachment",
                               "tempel teks panjang langsung ke kotak; tanpa ini, 32 KB ke atas menjadi lampiran .txt")),
        ]),
        (T("Anywhere", "Di mana saja"), [
            ("Ctrl+K", T("every action, command, conversation, file and project", "semua aksi, perintah, percakapan, file, dan proyek")),
            ("Ctrl+F", T("find words in this conversation", "cari kata di percakapan ini")),
            ("Ctrl+B", T("show or hide the chat history", "tampilkan atau sembunyikan riwayat obrolan")),
            ("Ctrl+Shift+G", T("show the changes in the files (git)", "lihat perubahan di file (git)")),
            ("Alt+↑ · Alt+↓", T("your question above or below", "pertanyaanmu di atas atau di bawah")),
            ("1 · 2 · 3", T("answer a permission or a question of Claude's", "jawab pertanyaan izin atau pertanyaan Claude")),
        ]),
        (T("While Claude works", "Saat Claude bekerja"), [
            (T("A message", "Pesan"), T("is read as soon as the current step is done", "dibaca begitu langkah yang sedang jalan selesai")),
            (T("/ ! #", "/ ! #"), T("wait until the turn ends", "menunggu giliran selesai")),
            (T("+ New", "+ Baru"), T("a second conversation beside this one, which goes on; both are under Running in the history",
                                     "percakapan kedua di samping yang ini, yang tetap jalan; keduanya ada di Sedang berjalan di riwayat")),
            ("/goal", T("Claude goes on until a condition is met: /goal the tests pass, or stop after 20 turns",
                        "Claude terus bekerja sampai kondisi terpenuhi: /goal tesnya lulus, atau berhenti setelah 20 giliran")),
        ]),
    ]



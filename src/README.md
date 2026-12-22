# src/

`claude-code-mini.py` (yang dipasang installer dan diunduh `--update`) **dirakit** dari folder ini oleh
`tools/build.py`: bagian Python bernomor disambung sesuai urutan `PARTS` di build.py, dan `gui/` (HTML, CSS, JS)
disisipkan sebagai string `GUI_HTML`. Jadi semua bagian berbagi satu namespace: fungsi di file mana pun bisa memakai
nama dari file lain, asal nama itu sudah ada saat kodenya *dijalankan* (bukan saat didefinisikan).

```bash
python tools/build.py           # tulis ulang claude-code-mini.py dari src/
python tools/build.py --check   # CI: gagal kalau claude-code-mini.py tidak sama dengan hasil rakitan src/
```

Edit di `src/`, jalankan build, lalu commit keduanya. Isi tiap bagian: tabel "The source" di
[docs/DEVELOPING.md](../docs/DEVELOPING.md).

Catatan:
- `00_bootstrap.py` jalan sebelum library terpasang: hanya library bawaan Python (`--setup`, `--doctor`, log).
- `class UI` (30_ui.py) dibangun dari mixin di `24_ui_view`, `26_ui_goal`, `27_ui_perms`, `28_ui_input`; `WebUI`
  (81_gui_web.py) menurunkan UI untuk GUI.
- Perintah slash baru: tambahkan keterangannya di `LOCAL_COMMANDS` (10_core.py) dan handler-nya dengan
  `@command("/nama")`, lalu beri tempat di `MENU_ORDER` (22_menu.py); tes unit memastikan semuanya sinkron.

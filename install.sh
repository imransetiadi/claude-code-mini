#!/usr/bin/env bash
# claude-code-mini: one-shot installer for macOS and Linux (Ubuntu/Debian).
#
#     curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | bash
#
# What it does:
#   1. Looks for a Python 3.10+ that can create a virtualenv. If there is none, installs one after asking:
#      via Homebrew (macOS), apt-get (Ubuntu/Debian, needs sudo), or uv (no sudo, into ~/.local).
#   2. Downloads the claude-code-mini.py of the newest release to ~/.local/share/claude-code-mini/, checks that it is the
#      published file (SHA-256) and runs --setup: virtualenv, libraries, and the command ~/.local/bin/claude-code-mini.
#   3. Adds a small block to your shell startup file (~/.zshrc, ~/.bashrc or ~/.bash_profile) that puts
#      ~/.local/bin on PATH and loads the API key.
#   4. Asks for your API key (hidden while typing), checks it with Anthropic (GET /v1/models, free), then
#      saves it in ~/.config/claude-code-mini/api_key, readable only by your account.
# Running this installer again = update to the latest version; an API key that is already saved is not asked again.
#
# Optional variables:
#   CCMINI_LANG=id    Indonesian messages (default: English); also remembered for claude-code-mini itself
#                     in ~/.config/claude-code-mini/config.json
#   CCMINI_NEW_KEY=1  ask for a new API key even if one is already saved
#   CCMINI_PYTHON     the Python to use (full path), instead of searching for one
#   CCMINI_REF        a release to install instead of the newest one (v1.7.0), or a branch/commit (not a release: no checksum)
#   CCMINI_REPO       the GitHub repository (default: imransetiadi/claude-code-mini), for a fork
#   CCMINI_SOURCE     a local claude-code-mini.py; used automatically when the installer runs from a repo clone
# Without a terminal (CI, Docker) the installer asks nothing: what is needed gets installed, the API key is skipped.
#
# Every step lives in a function and only runs on the last line, so a cut-off download runs nothing.
# Written for bash 3.2 (the macOS default).

if [ -z "${BASH_VERSION:-}" ]; then
    case "${CCMINI_LANG:-}" in
        id | ID | Id | in | IN | bahasa | Bahasa | indonesia* | Indonesia* | INDONESIA*)
            echo "Jalankan installer ini dengan bash:" >&2
            ;;
        *) echo "Run this installer with bash:" >&2 ;;
    esac
    echo "  curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | bash" >&2
    exit 1
fi

RC_BEGIN="# >>> claude-code-mini >>>"
RC_END="# <<< claude-code-mini <<<"
KEY_RE='^sk-ant-[A-Za-z0-9_-]{10,}$'

# ---------------------------------------------------------------- language
# t "English" "Indonesian" -> the text in the installer's language (LANG_ID=1: Indonesian, set in main).
t() { if [ "${LANG_ID:-0}" = 1 ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

# ---------------------------------------------------------------- tampilan
step() { printf '→ %s\n' "$*"; }
ok() { printf '%s✓%s %s\n' "$C_OK" "$C_0" "$*"; }
warn() { printf '%s!%s %s\n' "$C_WARN" "$C_0" "$*"; }
fail() {
    printf '%s✗%s %s\n' "$C_ERR" "$C_0" "$*" >&2
    exit 1
}
tilde() { # /home/budi/.zshrc -> ~/.zshrc (untuk pesan)
    case "$1" in
        "$HOME"/*) printf '%s/%s' "~" "${1#"$HOME"/}" ;;
        *) printf '%s' "$1" ;;
    esac
}

# ask "pertanyaan" -> 0 kalau ya. Tanpa terminal: otomatis ya.
ask() {
    [ "$HAVE_TTY" = 1 ] || return 0
    local a
    printf '%s [Y/n] ' "$1" >/dev/tty
    IFS= read -r a </dev/tty || a=""
    case "$a" in
        "" | y | Y | ya | Ya | YA | yes | Yes | YES) return 0 ;;
        *) return 1 ;;
    esac
}

download() { # download URL FILE
    # Dicoba berurutan sampai ada yang berhasil: curl dari snap, misalnya, tidak boleh menulis ke folder
    # tersembunyi di $HOME atau ke /tmp, padahal URL-nya baik-baik saja.
    if command -v curl >/dev/null 2>&1 && curl -fsSL --retry 2 -o "$2" "$1" 2>/dev/null && [ -s "$2" ]; then
        return 0
    fi
    if command -v wget >/dev/null 2>&1 && wget -qO "$2" "$1" 2>/dev/null && [ -s "$2" ]; then
        return 0
    fi
    if [ -n "${PY:-}" ] &&
        "$PY" -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' "$1" "$2" 2>/dev/null &&
        [ -s "$2" ]; then
        return 0
    fi
    return 1
}

# ---------------------------------------------------------------- Python
py_ver() { "$1" -c 'import platform; print(platform.python_version())' 2>/dev/null; }

# Isi PY dengan Python >= 3.10 yang bisa membuat virtualenv (modul venv + ensurepip). PY_NOVENV = Python yang
# versinya cukup tapi belum punya venv (Ubuntu/Debian: paket python3-venv belum terpasang).
find_python() {
    local c cands=() uvbin
    PY=""
    PY_NOVENV=""
    [ -n "${CCMINI_PYTHON:-}" ] && cands+=("$CCMINI_PYTHON")
    for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
        c="$(command -v "$c" 2>/dev/null)" && cands+=("$c")
    done
    uvbin="${XDG_BIN_HOME:-$HOME/.local/bin}"
    cands+=(/opt/homebrew/bin/python3 /usr/local/bin/python3 "$uvbin/python3.13" "$uvbin/python3")
    for c in /Library/Frameworks/Python.framework/Versions/3.*/bin/python3; do
        cands+=("$c")
    done
    for c in "${cands[@]}"; do
        [ -x "$c" ] || continue
        # macOS tanpa Command Line Tools: /usr/bin/python3 memunculkan dialog instalasi, jadi dilewati
        if [ "$c" = /usr/bin/python3 ] && [ "$OS" = macos ] && ! xcode-select -p >/dev/null 2>&1; then
            continue
        fi
        "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1 || continue
        if "$c" -c 'import venv, ensurepip' >/dev/null 2>&1; then
            PY="$c"
            return 0
        fi
        [ -n "$PY_NOVENV" ] || PY_NOVENV="$c"
    done
    return 1
}

SUDO=""
can_sudo() { # root: tanpa sudo. Tanpa terminal: hanya kalau sudo tidak minta password.
    if [ "$(id -u)" = 0 ]; then
        SUDO=""
        return 0
    fi
    command -v sudo >/dev/null 2>&1 || return 1
    if [ "$HAVE_TTY" = 1 ]; then
        SUDO="sudo"
        return 0
    fi
    sudo -n true 2>/dev/null || return 1
    SUDO="sudo -n"
}

apt_install() {
    step "apt-get install $* …"
    $SUDO env DEBIAN_FRONTEND=noninteractive apt-get update -qq </dev/null &&
        $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" </dev/null
}

install_uv_python() {
    local uv="" c
    for c in "$(command -v uv 2>/dev/null)" "${XDG_BIN_HOME:-$HOME/.local/bin}/uv" "$HOME/.cargo/bin/uv"; do
        if [ -n "$c" ] && [ -x "$c" ]; then
            uv="$c"
            break
        fi
    done
    if [ -z "$uv" ]; then
        step "$(t 'Installing uv (the Python manager from Astral, https://docs.astral.sh/uv/) into ~/.local/bin …' \
            'Memasang uv (pengelola Python dari Astral, https://docs.astral.sh/uv/) ke ~/.local/bin …')"
        download https://astral.sh/uv/install.sh "$TMP/uv-install.sh" || {
            warn "$(t 'Could not download the uv installer.' 'Gagal mengunduh installer uv.')"
            return 1
        }
        UV_NO_MODIFY_PATH=1 sh "$TMP/uv-install.sh" --quiet </dev/null || {
            warn "$(t 'Could not install uv.' 'Gagal memasang uv.')"
            return 1
        }
        uv="${XDG_BIN_HOME:-$HOME/.local/bin}/uv"
        [ -x "$uv" ] || {
            warn "$(t 'uv not found after installing it.' 'uv tidak ditemukan setelah dipasang.')"
            return 1
        }
    fi
    step "uv python install 3.13 …"
    "$uv" python install 3.13 </dev/null || return 1
    CCMINI_PYTHON="$("$uv" python find 3.13 2>/dev/null)" || return 1
}

ensure_python() {
    if find_python; then
        ok "Python $(py_ver "$PY") ($PY)"
        return 0
    fi
    if [ -n "$PY_NOVENV" ]; then
        warn "$(t "Python $(py_ver "$PY_NOVENV") is installed, but its venv module is not (package python3-venv)." \
            "Python $(py_ver "$PY_NOVENV") sudah ada, tapi modul venv-nya belum (paket python3-venv).")"
    else
        warn "$(t 'Python 3.10 or newer is not installed.' 'Python 3.10 atau yang lebih baru belum ada.')"
    fi
    if [ "$OS" = linux ] && command -v apt-get >/dev/null 2>&1 && can_sudo; then
        local pkgs=(python3 python3-venv)
        command -v git >/dev/null 2>&1 || pkgs+=(git)
        if ask "$(t "Install ${pkgs[*]} with apt-get${SUDO:+ (needs sudo)}?" "Pasang ${pkgs[*]} lewat apt-get${SUDO:+ (butuh sudo)}?")"; then
            if apt_install "${pkgs[@]}" && find_python; then
                ok "Python $(py_ver "$PY") ($PY)"
                return 0
            fi
            warn "$(t 'apt-get did not work, trying another way.' 'Lewat apt-get belum berhasil, coba cara lain.')"
        fi
    elif [ "$OS" = macos ] && command -v brew >/dev/null 2>&1; then
        if ask "$(t 'Install Python with Homebrew (brew install python)?' 'Pasang Python lewat Homebrew (brew install python)?')"; then
            step "brew install python …"
            if HOMEBREW_NO_INSTALL_CLEANUP=1 HOMEBREW_NO_ENV_HINTS=1 brew install python </dev/null && find_python; then
                ok "Python $(py_ver "$PY") ($PY)"
                return 0
            fi
            warn "$(t 'Homebrew did not work, trying another way.' 'Lewat Homebrew belum berhasil, coba cara lain.')"
        fi
    fi
    if ask "$(t 'Install Python 3.13 with uv into ~/.local (no sudo)?' 'Pasang Python 3.13 lewat uv ke ~/.local (tanpa sudo)?')"; then
        if install_uv_python && find_python; then
            ok "Python $(py_ver "$PY") ($PY)"
            return 0
        fi
    fi
    if [ "$OS" = macos ]; then
        fail "$(t 'Python 3.10+ is required. Install it first (e.g. brew install python, or from https://www.python.org/downloads/macos/), then run this installer again.' \
            'Butuh Python 3.10+. Pasang dulu (mis. brew install python, atau dari https://www.python.org/downloads/macos/), lalu jalankan installer ini lagi.')"
    fi
    fail "$(t 'Python 3.10+ with venv is required. Ubuntu/Debian: sudo apt install -y python3 python3-venv, then run this installer again.' \
        'Butuh Python 3.10+ dengan venv. Ubuntu/Debian: sudo apt install -y python3 python3-venv, lalu jalankan installer ini lagi.')"
}

# ---------------------------------------------------------------- claude-code-mini
# The newest release (or the one in CCMINI_REF=v1.7.0): REL_URL = where its files are, REL_SHA = SHA-256 of its
# claude-code-mini.py. From GitHub's API, or from the release's SHA256SUMS when the API can't be asked (it answers 60
# questions an hour per address). The checksum finds a damaged or cut off download; it isn't a signature.
find_release() {
    local api="${CCMINI_GITHUB:+$CCMINI_GITHUB/api}" web="${CCMINI_GITHUB:-https://github.com}/$REPO_SLUG/releases" out=""
    api="${api:-https://api.github.com}/repos/$REPO_SLUG/releases"
    if [ -n "$REF" ]; then api="$api/tags/$REF"; else api="$api/latest"; fi
    REL_TAG="$REF"
    REL_SHA=""
    if download "$api" "$TMP/release.json"; then
        out="$("$PY" -c '
import json, re, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
sha = [a.get("digest") or "" for a in r["assets"] if a["name"] == "claude-code-mini.py"][0]
if re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+", r["tag_name"]) and re.fullmatch("sha256:[0-9a-f]{64}", sha):
    print(r["tag_name"], sha[7:])' "$TMP/release.json" 2>/dev/null)" || out=""
    fi
    if [ -n "$out" ]; then
        REL_TAG="${out%% *}"
        REL_SHA="${out##* }"
    fi
    if [ -n "$REL_TAG" ]; then REL_URL="$web/download/$REL_TAG"; else REL_URL="$web/latest/download"; fi
    if [ -z "$REL_SHA" ] && download "$REL_URL/SHA256SUMS" "$TMP/SHA256SUMS"; then
        REL_SHA="$(sed -n 's/^\([0-9a-f]\{64\}\) [ *]claude-code-mini\.py$/\1/p' "$TMP/SHA256SUMS" | head -n 1)"
    fi
    [ -n "$REL_SHA" ]
}

fetch_script() {
    local src="${CCMINI_SOURCE:-}" new="$DATA_DIR/.claude-code-mini.py.new" here url
    if [ -z "$src" ] && [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
        here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
        [ -f "$here/claude-code-mini.py" ] && src="$here/claude-code-mini.py"
    fi
    mkdir -p "$DATA_DIR" || fail "$(t "Could not create folder $DATA_DIR" "Tidak bisa membuat folder $DATA_DIR")"
    if [ -n "$src" ]; then
        step "$(t "Using $src" "Memakai $src")"
        cp "$src" "$new" || fail "$(t "Could not copy $src" "Gagal menyalin $src")"
    elif [ -n "$REF" ] && ! [[ $REF =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        url="https://raw.githubusercontent.com/$REPO_SLUG/$REF/claude-code-mini.py"
        step "$(t "Downloading claude-code-mini.py from $REF (not a release, so there is no checksum) …" \
            "Mengunduh claude-code-mini.py dari $REF (bukan rilis, jadi tidak ada checksum) …")"
        download "$url" "$new" || fail "$(t "Could not download $url" "Gagal mengunduh $url")"
    else
        step "$(t "Looking for the ${REF:-newest} release …" "Mencari rilis ${REF:-terbaru} …")"
        find_release || fail "$(t "Could not find the ${REF:-newest} release of $REPO_SLUG on GitHub. Check the internet connection, then run this installer again." \
            "Rilis ${REF:-terbaru} dari $REPO_SLUG tidak ditemukan di GitHub. Cek koneksi internet, lalu jalankan installer ini lagi.")"
        step "$(t "Downloading claude-code-mini.py ${REL_TAG:-} …" "Mengunduh claude-code-mini.py ${REL_TAG:-} …")"
        url="$REL_URL/claude-code-mini.py"
        download "$url" "$new" || fail "$(t "Could not download $url" "Gagal mengunduh $url")"
        if [ "$("$PY" -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$new")" != "$REL_SHA" ]; then
            rm -f "$new"
            fail "$(t "The download is not the file that was published (its SHA-256 is different): it was damaged on the way. Run this installer again." \
                "Hasil unduhannya bukan file yang dirilis (SHA-256-nya berbeda): file itu rusak di jalan. Jalankan installer ini lagi.")"
        fi
        ok "$(t "Checked: this is the published file (SHA-256)" "Diperiksa: ini file yang dirilis (SHA-256)")"
    fi
    # unduhan yang terpotong atau halaman error tidak boleh menggantikan versi yang sudah terpasang
    if ! "$PY" -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' "$new" 2>/dev/null ||
        ! grep -q "def bootstrap" "$new"; then
        rm -f "$new"
        fail "$(t 'The downloaded claude-code-mini.py is incomplete. Try running this installer again.' \
            'File claude-code-mini.py yang didapat tidak utuh. Coba jalankan installer ini lagi.')"
    fi
    # the version that is replaced: --setup keeps it for claude-code-mini --rollback
    [ ! -f "$DATA_DIR/claude-code-mini.py" ] || cp -f "$DATA_DIR/claude-code-mini.py" "$DATA_DIR/.claude-code-mini.py.old" || true
    mv -f "$new" "$DATA_DIR/claude-code-mini.py" ||
        fail "$(t "Could not install $DATA_DIR/claude-code-mini.py" "Gagal memasang $DATA_DIR/claude-code-mini.py")"
}

run_setup() {
    step "$(t 'Running claude-code-mini --setup …' 'Menjalankan claude-code-mini --setup …')"
    CCMINI_INSTALLER=1 "$PY" "$DATA_DIR/claude-code-mini.py" --setup </dev/null ||
        fail "$(t '--setup failed (see the messages above). Fix the cause, then run this installer again.' \
            '--setup gagal (lihat pesan di atas). Perbaiki penyebabnya lalu jalankan installer ini lagi.')"
}

# Installer dijalankan dengan CCMINI_LANG=id: ingat pilihan bahasa itu untuk aplikasinya juga, dengan menggabungkan
# {"language": "id"} ke config.json (key lain dipertahankan). Gagal = dilewati diam-diam; bahasa Inggris tidak ditulis.
save_lang() {
    [ "${LANG_ID:-0}" = 1 ] || return 0
    { mkdir -p "$CONF_DIR" && chmod 700 "$CONF_DIR"; } 2>/dev/null || return 0
    "$PY" -c '
import json, os, sys
p = sys.argv[1]
d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
if not isinstance(d, dict):
    sys.exit(1)
d["language"] = "id"
with open(p + ".new", "w", encoding="utf-8") as f:
    f.write(json.dumps(d, indent=2) + "\n")
os.replace(p + ".new", p)' "$CONF_DIR/config.json" >/dev/null 2>&1 || rm -f "$CONF_DIR/config.json.new" 2>/dev/null
    return 0
}

# ---------------------------------------------------------------- shell: PATH + API key
# File startup shell yang diberi blok PATH + API key. RC = file utama (untuk pesan "source …").
detect_rc() {
    SHELL_NAME="$(basename "${SHELL:-bash}")"
    RC=""
    RC2="" # file kedua: ~/.bashrc untuk shell login sh/dash/ksh, karena bash interaktif hanya membaca ~/.bashrc
    case "$SHELL_NAME" in
        zsh) RC="${ZDOTDIR:-$HOME}/.zshrc" ;;
        bash)
            if [ "$OS" = macos ]; then # shell login: bash membaca file pertama yang ada dari ketiganya
                RC="$HOME/.bash_profile"
                [ -f "$HOME/.bash_profile" ] || { [ -f "$HOME/.bash_login" ] && RC="$HOME/.bash_login"; } ||
                    { [ -f "$HOME/.profile" ] && RC="$HOME/.profile"; } || true
            else
                RC="$HOME/.bashrc"
            fi
            ;;
        fish) RC="" ;;
        *)
            RC="$HOME/.profile"
            [ -f "$HOME/.bashrc" ] && RC2="$HOME/.bashrc"
            ;;
    esac
}

write_rc_block() {
    local f done_files="" had_files=""
    if [ -z "$RC" ]; then
        warn "$(t "Shell $SHELL_NAME: add ~/.local/bin to PATH and load the API key yourself, for example:" \
            "Shell $SHELL_NAME: tambahkan sendiri ~/.local/bin ke PATH dan muat API key-nya, misalnya:")"
        printf '    fish_add_path ~/.local/bin\n'
        printf '    echo %s >> ~/.config/fish/config.fish\n' \
            "'test -r ~/.config/claude-code-mini/api_key; and read -gx ANTHROPIC_API_KEY < ~/.config/claude-code-mini/api_key'"
        return 0
    fi
    for f in "$RC" ${RC2:+"$RC2"}; do
        if [ -f "$f" ] && grep -qF "$RC_BEGIN" "$f"; then
            had_files="${had_files:+$had_files, }$(tilde "$f")"
            continue
        fi
        # shellcheck disable=SC2016 # sengaja tanpa ekspansi: $PATH dan $HOME dibaca saat shell baru dimulai
        {
            printf '\n%s\n' "$RC_BEGIN"
            printf '%s\n' 'case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac'
            printf '%s\n' 'if [ -r "$HOME/.config/claude-code-mini/api_key" ]; then read -r ANTHROPIC_API_KEY < "$HOME/.config/claude-code-mini/api_key"; export ANTHROPIC_API_KEY; fi'
            printf '%s\n' "$RC_END"
        } >>"$f" 2>/dev/null || {
            # File startup yang tidak bisa ditulis (read-only, dikelola home-manager): instalasinya sendiri sudah
            # berhasil, jadi cukup beri tahu apa yang perlu ditambahkan sendiri, lalu lanjut ke API key.
            warn "$(t "Could not write $(tilde "$f"). Add these two lines to your shell startup file yourself:" \
                "Tidak bisa menulis $(tilde "$f"). Tambahkan sendiri dua baris ini ke file startup shell-mu:")"
            printf '    %s\n' 'export PATH="$HOME/.local/bin:$PATH"'
            printf '    %s\n' '[ -r "$HOME/.config/claude-code-mini/api_key" ] && read -r ANTHROPIC_API_KEY < "$HOME/.config/claude-code-mini/api_key" && export ANTHROPIC_API_KEY'
            continue
        }
        done_files="${done_files:+$done_files, }$(tilde "$f")"
    done
    [ -z "$had_files" ] || ok "$(t "PATH and API key are already loaded by $had_files" "PATH dan API key sudah dimuat oleh $had_files")"
    [ -z "$done_files" ] || ok "$(t "$done_files: ~/.local/bin is on PATH and the API key loads automatically in new terminals" \
        "$done_files: ~/.local/bin masuk PATH dan API key dimuat otomatis di terminal baru")"
}

# Cetak kode HTTP GET /v1/models dengan key ini (200 = diterima), 0 kalau tidak tersambung.
# Key dikirim lewat stdin/env, bukan argumen command, supaya tidak terlihat di daftar proses.
check_key() {
    local code
    if command -v curl >/dev/null 2>&1; then
        code="$(printf 'x-api-key: %s\n' "$1" | curl -sS -o /dev/null -w '%{http_code}' --max-time 20 \
            -H @- -H 'anthropic-version: 2023-06-01' "$API_URL/v1/models" 2>/dev/null)" || code=0
    else
        code="$(CCM_KEY="$1" CCM_URL="$API_URL/v1/models" "$PY" -c '
import os, urllib.error, urllib.request
req = urllib.request.Request(os.environ["CCM_URL"], headers={"x-api-key": os.environ["CCM_KEY"], "anthropic-version": "2023-06-01"})
try:
    print(urllib.request.urlopen(req, timeout=20).status)
except urllib.error.HTTPError as e:
    print(e.code)
except Exception:
    print(0)' 2>/dev/null)" || code=0
    fi
    case "$code" in
        "" | 000) code=0 ;;
    esac
    printf '%s' "$code"
}

# Minta key sampai 3 kali; KEY kosong kalau dilewati.
prompt_key() {
    local k code tries=0
    KEY=""
    # shellcheck disable=SC2059 # format string dipilih lewat t
    printf "$(t '\nAPI key from %shttps://platform.claude.com/settings/keys%s (starts with sk-ant-…).\n' \
        '\nAPI key dari %shttps://platform.claude.com/settings/keys%s (awalnya sk-ant-…).\n')" "$C_B" "$C_0"
    while [ "$tries" -lt 3 ]; do
        tries=$((tries + 1))
        printf '%s' "$(t 'Paste your API key (hidden; empty Enter = skip): ' \
            'Tempel API key (tidak tampil di layar; Enter kosong = lewati): ')" >/dev/tty
        IFS= read -rs k </dev/tty || k=""
        printf '\n' >/dev/tty
        k="$(printf '%s' "$k" | tr -d '[:space:][:cntrl:]')"
        [ -n "$k" ] || return 0
        if ! [[ $k =~ $KEY_RE ]]; then
            warn "$(t "That is not an Anthropic API key (it must start with sk-ant-). Try again." \
                "Itu bukan API key Anthropic (harus diawali sk-ant-). Coba lagi.")"
            continue
        fi
        step "$(t 'Checking the key with Anthropic …' 'Mengecek key ke Anthropic …')"
        code="$(check_key "$k")"
        case "$code" in
            200)
                ok "$(t 'Key accepted by Anthropic' 'Key diterima Anthropic')"
                KEY="$k"
                return 0
                ;;
            401 | 403)
                warn "$(t "Key rejected by Anthropic ($code): a typo, deleted, or from another workspace. Try again." \
                    "Key ditolak Anthropic ($code): salah ketik, sudah dihapus, atau dari workspace lain. Coba lagi.")"
                ;;
            *)
                warn "$(t "Could not check the key (no connection to $API_URL, code $code). Saving it anyway." \
                    "Key belum bisa dicek (tidak tersambung ke $API_URL, kode $code). Key tetap disimpan.")"
                KEY="$k"
                return 0
                ;;
        esac
    done
    warn "$(t 'Failed three times.' 'Tiga kali gagal.')"
}

save_key() {
    if ! { mkdir -p "$CONF_DIR" && chmod 700 "$CONF_DIR"; }; then
        fail "$(t "Could not create folder $CONF_DIR" "Tidak bisa membuat folder $CONF_DIR")"
    fi
    if ! { (umask 077 && printf '%s\n' "$1" >"$KEY_FILE.new") && mv -f "$KEY_FILE.new" "$KEY_FILE" &&
        chmod 600 "$KEY_FILE"; }; then
        fail "$(t "Could not save the API key to $KEY_FILE" "Gagal menyimpan API key ke $KEY_FILE")"
    fi
    ok "$(t "API key saved in $(tilde "$KEY_FILE") (readable only by your account)" \
        "API key disimpan di $(tilde "$KEY_FILE") (hanya bisa dibaca akunmu)")"
}

key_in_startup_files() { # key yang ditulis manual (export ANTHROPIC_API_KEY=…) di file startup shell
    local f
    for f in "${ZDOTDIR:-$HOME}/.zshrc" "${ZDOTDIR:-$HOME}/.zshenv" "${ZDOTDIR:-$HOME}/.zprofile" "$HOME/.bashrc" \
        "$HOME/.bash_profile" "$HOME/.profile"; do
        [ -f "$f" ] && grep -q '^[[:space:]]*export[[:space:]][[:space:]]*ANTHROPIC_API_KEY=' "$f" && return 0
    done
    return 1
}

setup_key() {
    KEY_STATE=missing
    if [ -z "${CCMINI_NEW_KEY:-}" ]; then
        if [ -s "$KEY_FILE" ]; then
            ok "$(t "API key already saved ($(tilde "$KEY_FILE")); replace it with: claude-code-mini --set-key" \
                "API key sudah tersimpan ($(tilde "$KEY_FILE")); ganti dengan: claude-code-mini --set-key")"
            KEY_STATE=saved
            return 0
        fi
        if [ -n "${ANTHROPIC_API_KEY:-}" ]; then
            KEY_STATE="env"
            if key_in_startup_files; then
                ok "$(t 'ANTHROPIC_API_KEY is already set in a shell startup file' 'ANTHROPIC_API_KEY sudah di-set di file startup shell')"
                return 0
            fi
            ok "$(t 'ANTHROPIC_API_KEY is already set in this terminal' 'ANTHROPIC_API_KEY sudah di-set di terminal ini')"
            if [ "$HAVE_TTY" = 1 ] && ask "$(t 'Save it too, so new terminals use it right away?' 'Simpan juga supaya terminal baru langsung memakainya?')"; then
                save_key "$ANTHROPIC_API_KEY"
            fi
            return 0
        fi
    fi
    if [ "$HAVE_TTY" != 1 ]; then
        warn "$(t 'API key not saved: run this installer again in a terminal to enter it.' \
            'API key belum disimpan: jalankan installer ini lagi di terminal untuk memasukkannya.')"
        return 0
    fi
    prompt_key
    if [ -n "$KEY" ]; then
        save_key "$KEY"
        KEY_STATE=saved
    else
        warn "$(t 'API key skipped. Run this installer again any time to enter it.' \
            'API key dilewati. Jalankan installer ini lagi kapan saja untuk memasukkannya.')"
    fi
}

finish() {
    local src_cmd=""
    [ -n "$RC" ] && src_cmd="source $(tilde "$RC")"
    # shellcheck disable=SC2059 # format string dipilih lewat t
    printf "$(t '\n%s✓ claude-code-mini is ready.%s\n' '\n%s✓ claude-code-mini siap dipakai.%s\n')" "$C_OK$C_B" "$C_0"
    if [ -n "$src_cmd" ]; then
        # shellcheck disable=SC2059
        printf "$(t '  Open a new terminal (or run  %s ), go to your project folder, then type:\n' \
            '  Buka terminal baru (atau jalankan  %s ), masuk ke folder proyekmu, lalu ketik:\n')" "$src_cmd"
    else
        printf '%s\n' "$(t '  Open a new terminal, go to your project folder, then type:' \
            '  Buka terminal baru, masuk ke folder proyekmu, lalu ketik:')"
    fi
    # shellcheck disable=SC2059
    printf "$(t '    %sclaude-code-mini%s          (in the terminal)\n' '    %sclaude-code-mini%s          (di terminal)\n')" "$C_B" "$C_0"
    # shellcheck disable=SC2059
    printf "$(t '    %sclaude-code-mini --gui%s    (in the browser)\n' '    %sclaude-code-mini --gui%s    (di browser)\n')" "$C_B" "$C_0"
    if [ "$(uname -s)" = "Darwin" ]; then
        printf '%s\n' "$(t '  Or click the "Claude Code Mini" app (Launchpad / Spotlight / ~/Applications).' \
            '  Atau klik aplikasi "Claude Code Mini" (Launchpad / Spotlight / ~/Applications).')"
    elif [ -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/claude-code-mini.desktop" ]; then
        printf '%s\n' "$(t '  Or open "Claude Code Mini" from the app menu.' \
            '  Atau buka "Claude Code Mini" dari menu aplikasi.')"
    fi
    if [ "$KEY_STATE" = missing ]; then
        printf '%s\n' "$(t '  No API key yet: run this installer again to enter it.' \
            '  Belum ada API key: jalankan installer ini lagi untuk memasukkannya.')"
    fi
    if ! command -v git >/dev/null 2>&1 || { [ "$OS" = macos ] && ! xcode-select -p >/dev/null 2>&1; }; then
        if [ "$OS" = macos ]; then
            printf '%s\n' "$(t '  Optional: git is not installed. Install it with  xcode-select --install' \
                '  Opsional: git belum ada. Pasang dengan  xcode-select --install')"
        else
            printf '%s\n' "$(t '  Optional: git is not installed. Install it with  sudo apt install -y git' \
                '  Opsional: git belum ada. Pasang dengan  sudo apt install -y git')"
        fi
    fi
    printf '%s\n' "$(t '  Update to the latest version: claude-code-mini --update (or run this install command again).' \
        '  Update ke versi terbaru: claude-code-mini --update (atau jalankan perintah instalasi ini lagi).')"
    printf '%s\n' "$(t '  Change the API key (rotate): claude-code-mini --set-key' \
        '  Ganti API key (rotate): claude-code-mini --set-key')"
}

# Terminal bash di Windows (Git Bash, MSYS2, Cygwin, terminal lokal MobaXterm): bukan console Windows, jadi
# claude-code-mini tidak bisa dipakai di sini. Arahkan ke PowerShell, tempat installer Windows dan aplikasinya jalan.
windows_bash() {
    # shellcheck disable=SC2059 # format string dipilih lewat t
    {
        printf "$(t '%s✗%s This is a bash terminal on Windows (Git Bash, MobaXterm, Cygwin). On Windows, claude-code-mini is installed\n' \
            '%s✗%s Ini terminal bash di Windows (Git Bash, MobaXterm, Cygwin). Di Windows, claude-code-mini dipasang\n')" "$C_ERR" "$C_0"
        printf '%s\n' "$(t '  and used from PowerShell:' '  dan dipakai lewat PowerShell:')"
        printf "$(t '  1. Open PowerShell: press the Windows key, type %sPowerShell%s (or %sTerminal%s), then Enter.\n' \
            '  1. Buka PowerShell: tekan tombol Windows, ketik %sPowerShell%s (atau %sTerminal%s), lalu Enter.\n')" "$C_B" "$C_0" "$C_B" "$C_0"
        printf '%s\n' "$(t '  2. Paste and run:' '  2. Tempel dan jalankan:')"
        printf '       %sirm https://raw.githubusercontent.com/%s/%s/install.ps1 | iex%s\n' "$C_B" "$REPO_SLUG" "$REF" "$C_0"
        printf '%s\n' "$(t '  Once installed, run claude-code-mini in Windows Terminal (PowerShell, or Git Bash inside it),' \
            '  Sesudah terpasang, jalankan claude-code-mini di Windows Terminal (PowerShell, atau Git Bash di dalamnya),')"
        printf '%s\n' "$(t '  not in the MobaXterm local terminal or a separate Git Bash window: neither is a Windows console.' \
            '  bukan di terminal lokal MobaXterm atau jendela Git Bash terpisah: keduanya bukan console Windows.')"
    } >&2
    exit 1
}

main() {
    set -u
    set -o pipefail
    LANG_ID=0 # bahasa pesan installer: Inggris, kecuali CCMINI_LANG=id (sama dengan aplikasinya)
    case "$(printf '%s' "${CCMINI_LANG:-}" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')" in
        id | in | indonesia | indonesian | bahasa) LANG_ID=1 ;;
    esac
    if [ -t 1 ]; then
        C_OK=$'\033[32m' C_WARN=$'\033[33m' C_ERR=$'\033[31m' C_B=$'\033[1m' C_0=$'\033[0m'
    else
        C_OK="" C_WARN="" C_ERR="" C_B="" C_0=""
    fi
    HAVE_TTY=0
    if (exec </dev/tty) 2>/dev/null; then HAVE_TTY=1; fi
    REPO_SLUG="${CCMINI_REPO:-imransetiadi/claude-code-mini}"
    REF="${CCMINI_REF:-}"
    case "$(uname -s)" in
        Darwin) OS=macos ;;
        Linux) OS=linux ;; # termasuk WSL: memasang versi Linux di dalam WSL
        MINGW* | MSYS* | CYGWIN*) windows_bash ;;
        *)
            [ "${OS:-}" != Windows_NT ] || windows_bash # variabel OS dari Windows sendiri
            fail "$(t "This installer is for macOS and Linux. On Windows (PowerShell): irm https://raw.githubusercontent.com/$REPO_SLUG/main/install.ps1 | iex" \
                "Installer ini untuk macOS dan Linux. Di Windows (PowerShell): irm https://raw.githubusercontent.com/$REPO_SLUG/main/install.ps1 | iex")"
            ;;
    esac
    DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/claude-code-mini"
    CONF_DIR="$HOME/.config/claude-code-mini"
    KEY_FILE="$CONF_DIR/api_key"
    API_URL="${ANTHROPIC_BASE_URL:-https://api.anthropic.com}"
    API_URL="${API_URL%/}"
    TMP="$(mktemp -d 2>/dev/null || mktemp -d -t ccmini)" ||
        fail "$(t 'Could not create a temporary folder' 'Tidak bisa membuat folder sementara')"
    # Ctrl+C saat key diketik (read -s mematikan echo): kembalikan echo terminal sebelum keluar
    trap 'if [ "$HAVE_TTY" = 1 ]; then stty echo </dev/tty 2>/dev/null; fi; rm -rf "$TMP"' EXIT

    printf '%s⚛ claude-code-mini%s · installer (%s)\n' "$C_B" "$C_0" "$OS"
    ensure_python
    fetch_script
    run_setup
    save_lang
    detect_rc
    write_rc_block
    setup_key
    finish
}

main "$@"

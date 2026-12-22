# ---------- KaTeX and Mermaid: downloaded once by --setup, then formulas and diagrams need no internet ----------
# Only Python's own library here (--setup runs this). The files come from the npm registry, or from jsDelivr when that
# can't be reached; it doesn't matter which, because every file has to match the hash below. A new version: change the
# name and the hashes (base64 of SHA-384: openssl dgst -sha384 -binary FILE | base64 -w0).
LIB_DIR = DATA_DIR / "lib"
KATEX, MERMAID = "katex-0.19.1", "mermaid-13.0.0"
PAGE_LIBS: dict[str, dict[str, str]] = {
    KATEX: {
        "katex.min.js": "a1WQdjRj162i159OYq041X6I4K8NenkrI09LlPmiHg0YOb7CR+wJOraXwK9abpnE",
        "katex.min.css": "WwGtaC6ywCHxA5cstpj/3+xIZvTez8dq2IcBQaXRkenHZ7FVVq1ZROtURwfbtTlG",
        "fonts/KaTeX_AMS-Regular.woff2": "PY9KakbvJJoGRFr9TsImY6e9PzVmMRFtphQ0xTPhQj7VgIR9nnPXP2nA4P49sNux",
        "fonts/KaTeX_Caligraphic-Bold.woff2": "GhFwF3Lk94gRRX3fKvK8qVRIaPRKBawaOWoLpTeJCC1rYaTrY7A8sjVjyaJCdvb0",
        "fonts/KaTeX_Caligraphic-Regular.woff2": "0LpsQdZ8FRkW+0vIhMl+kNMsgYPhTA7pbCJDt43k6AHTpq7dv67sLl+bIaMuOiON",
        "fonts/KaTeX_Fraktur-Bold.woff2": "23N9yDc6628Shv+2pdeDIDYIXemJPKfZaANtneHGjhBoaxqeQsZQFBRLj+0/drG9",
        "fonts/KaTeX_Fraktur-Regular.woff2": "N4B5/o3aSwC8EE7MIGghu2mB6cSIwYHNyiY9bhuVnozyLoHpYT+VEEjdYqJ+7mN7",
        "fonts/KaTeX_Main-Bold.woff2": "MnzwPa3V5+Sly78huHTxfNszB+vQQmvhX4O4+m3UZ7LzQoA9wxEhsgxQsvW1y8dV",
        "fonts/KaTeX_Main-BoldItalic.woff2": "XtHiL6YLLShFl6oq2ZOcqTQBsloU+AvJDaGE7Xz/76bt4BWZuJn8tsj7dHnKndKi",
        "fonts/KaTeX_Main-Italic.woff2": "pZ+saBD2/qiUjsKqk1z1NqixWQMZGxYCRcit0Dqfscp5Mj2xUX8bxMm8iKOYsAsQ",
        "fonts/KaTeX_Main-Regular.woff2": "K4rU/m6R4ygdFA2s4iphVuNOm4ksiQlo7BPut2DKbuGQFsmOTsh1vie2QdS8+qD/",
        "fonts/KaTeX_Math-BoldItalic.woff2": "/bG/IuB65SsDidFgz28e7vwT1pxHih+EkPgQpjqmDVtOaSsPi/CXI7uT4nJnozAI",
        "fonts/KaTeX_Math-Italic.woff2": "ahAgpD3waV7F+QiHuM0WaQnVF/FMS0RXhS0dsThbGBuwv3RPHoxvT/8UGwzyOATH",
        "fonts/KaTeX_SansSerif-Bold.woff2": "FWRmzdMUcxpbgWzOqA1THk/7QOuMshS6cTUeprW3TVnzjVrGnO9oCvWhE9lEwgGX",
        "fonts/KaTeX_SansSerif-Italic.woff2": "cIAn4buHZvRkXL5LFuK8pAPVzxv0niY78zTOBRHvRmalHZh9IYFAzZQPwNnHj05g",
        "fonts/KaTeX_SansSerif-Regular.woff2": "hFb2fFUxKsM3r80syP3hRUPdmRjMS09eYDF7almTU926xWabYjc1wdbrC7CaV5N/",
        "fonts/KaTeX_Script-Regular.woff2": "A6AdZ/mywRJao07EiGdwk4swWZyx+X1pi9aYMAdEYNUcIzbZzbrOlEnIBFn2tUvI",
        "fonts/KaTeX_Size1-Regular.woff2": "vXXP3yBdT6+htUbz5gNLFqA/PE6AUmW++GDGZTnxOaHX2IFPIG1ie1qo3Ra6QXHy",
        "fonts/KaTeX_Size2-Regular.woff2": "hCKAtKJzh4FhbOKEWInGgZoaS+sek0VFv7B866K51w2+KRZ5E6GJcpWQHbEPGPZz",
        "fonts/KaTeX_Size3-Regular.woff2": "dJES0vnXQqt06SV8gVM87Qsddvp2jjMCSjJ/jfADNWOP1feq4AqxkHeo/HZRTeya",
        "fonts/KaTeX_Size4-Regular.woff2": "N0i7aW7M3/ioHKtRjR78Td+YATjbmUh0waMuUQOjBtv/bp4qTWd58I4etzZ71USy",
        "fonts/KaTeX_Typewriter-Regular.woff2": "EwGF1si4JOX2592vVUMe7CnToRBlq2lo+w+8tVWLrJW5ZiwBuSry7Ozgs+cGHjmB",
    },
    MERMAID: {
        "mermaid.min.js": "TxQHtmX41zT7+Usuq2Lc2q3Scx8O5jnvSSzQp9Gc4i6ikEsihcZ8gi3eLehP3b5F",
    },
}
LIB_MAX = 40 * 1024 * 1024
_LIB_LOCK = threading.Lock()
_LIB_READY: dict[tuple[str, str], bytes] = {}  # checked files, kept in memory by the GUI
_LIB_FAILED: dict[str, float] = {}  # library -> when its download failed: an answer with ten diagrams tries once


def lib_ok(lib: str, name: str, data: bytes) -> bool:
    import hashlib

    return base64.b64encode(hashlib.sha384(data).digest()).decode() == PAGE_LIBS[lib][name]


def lib_saved(lib: str, name: str) -> bytes | None:
    """The file from this computer; None when it isn't there or isn't the one it should be."""
    if (lib, name) not in _LIB_READY:
        try:
            data = (LIB_DIR / lib / name).read_bytes()
        except OSError:
            return None
        if not lib_ok(lib, name, data):
            return None
        _LIB_READY[lib, name] = data
    return _LIB_READY[lib, name]


def missing_libs() -> list[str]:
    return [lib for lib, files in PAGE_LIBS.items() if any(lib_saved(lib, name) is None for name in files)]


def _lib_from_npm(lib: str, timeout: float) -> dict[str, bytes]:
    import tarfile

    name, version = lib.rsplit("-", 1)
    pack = fetch(f"https://registry.npmjs.org/{name}/-/{name}-{version}.tgz", timeout, LIB_MAX)[0]
    out = {}
    with tarfile.open(fileobj=io.BytesIO(pack), mode="r:gz") as tar:  # read in memory, never unpacked to the disk
        for member in tar:
            file = member.name.removeprefix("package/dist/")
            if file in PAGE_LIBS[lib] and member.isfile() and member.size < LIB_MAX:
                out[file] = tar.extractfile(member).read()  # type: ignore[union-attr]
    return out


def _lib_from_cdn(lib: str, timeout: float) -> dict[str, bytes]:
    name, version = lib.rsplit("-", 1)
    return {file: fetch(f"https://cdn.jsdelivr.net/npm/{name}@{version}/dist/{file}", timeout, LIB_MAX)[0] for file in PAGE_LIBS[lib]}


def get_lib(lib: str, timeout: float = 30) -> str:
    """Download a library that isn't here yet. Returns "" or why it didn't work; never an exception."""
    why = ""
    with _LIB_LOCK:
        if lib not in missing_libs():
            return ""
        if time.time() - _LIB_FAILED.get(lib, 0) < 30:
            return T("the download just failed", "unduhannya baru saja gagal")
        for source in (_lib_from_npm, _lib_from_cdn):
            try:
                files = source(lib, timeout)
                wrong = [name for name in PAGE_LIBS[lib] if name not in files or not lib_ok(lib, name, files[name])]
                if wrong:
                    raise ReleaseError(T(f"{wrong[0]} isn't the file it should be", f"{wrong[0]} bukan file yang seharusnya"))
                for name, data in files.items():
                    dst = LIB_DIR / lib / name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.new")
                    tmp.write_bytes(data)
                    os.replace(tmp, dst)
                _LIB_FAILED.pop(lib, None)
                return ""
            except Exception as e:  # no internet, a proxy page instead of the file, a full disk: the next source, or later
                why = why or str(getattr(e, "reason", "") or e) or type(e).__name__
        _LIB_FAILED[lib] = time.time()
    return why


def setup_libs() -> None:
    """The last step of --setup. It isn't an error when this fails: the GUI tries again when an answer needs it."""
    todo = missing_libs()
    if todo:
        _say("→", T("Downloading the formula and diagram libraries (about 6 MB, only once) …",
                    "Mengunduh library rumus dan diagram (sekitar 6 MB, sekali saja) …"))
    why = next(filter(None, map(get_lib, todo)), "")  # stops at the first one that fails
    if why:
        _say("!", T(f"Formulas and diagrams don't work offline yet ({why}). The GUI downloads them when an answer needs them.",
                    f"Rumus dan diagram belum bisa tampil tanpa internet ({why}). GUI mengunduhnya saat ada jawaban yang membutuhkannya."), "yellow")
        return
    with contextlib.suppress(OSError):
        for old in LIB_DIR.iterdir():  # versions that this app doesn't use any more
            if old.name not in PAGE_LIBS and old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
    _say("✓", T("Formulas and diagrams work without internet", "Rumus dan diagram tampil tanpa internet"), "green")


def page_lib(lib: str, name: str) -> bytes | None:
    """For the GUI: the file, downloaded first when it isn't here yet."""
    if name not in PAGE_LIBS.get(lib, {}):
        return None
    data = lib_saved(lib, name)
    if data is None:
        why = get_lib(lib)
        if why:
            LOG.warning("library %s tidak bisa diunduh: %s", lib, why)
        data = lib_saved(lib, name)
    return data

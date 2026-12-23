"""Jalankan tes claude-code-mini lewat pytest (opsional; script tesnya sendiri tetap bisa dijalankan langsung).

    pytest tests/                         # unit test + alur offline (butuh claude-agent-sdk, rich, prompt_toolkit di Python ini)
    CCMINI_PYTEST_ALL=1 pytest tests/     # + tes GUI dan end-to-end (butuh pyte + ptyprocess/pywinpty, lihat e2e.py)

Tiap script dijalankan sebagai proses terpisah; kalau gagal, baris "FAIL ..." dari script-nya ikut ditampilkan."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ALL = bool(os.environ.get("CCMINI_PYTEST_ALL"))


def run_suite(name: str, timeout: int) -> None:
    r = subprocess.run([sys.executable, str(HERE / name)], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    fails = [line for line in r.stdout.splitlines() if line.startswith("FAIL ")]
    assert r.returncode == 0, "\n".join(fails) or (r.stdout[-3000:] + r.stderr[-3000:])


def test_unit() -> None:
    run_suite("unit.py", 900)


def test_flows() -> None:
    run_suite("flows.py", 600)


@pytest.mark.skipif(not ALL, reason="set CCMINI_PYTEST_ALL=1 untuk tes GUI")
def test_gui() -> None:
    run_suite("gui.py", 1800)


@pytest.mark.skipif(not ALL, reason="set CCMINI_PYTEST_ALL=1 untuk tes end-to-end")
def test_e2e() -> None:
    run_suite("e2e.py", 3600)

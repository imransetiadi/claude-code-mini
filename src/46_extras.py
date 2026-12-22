# ---------- batas biaya harian/bulanan, notifikasi ke ponsel, token cache, kode QR ----------
BUDGET_PERIODS = {"day": "day", "daily": "day", "today": "day", "hari": "day", "harian": "day",
                  "month": "month", "monthly": "month", "bulan": "month", "bulanan": "month"}
BUDGET_WARN_AT = 80  # persen: peringatan sekali per periode
BUDGET_OFF_WORDS = {"off", "none", "0", "hapus", "mati", "clear", "remove"}
_BUDGET_SAID: set[tuple[str, float, str]] = set()  # (periode, awal periode, "warn" | "over") yang sudah diumumkan


def period_start(period: str, now: float | None = None) -> float:
    """Awal hari ini / awal bulan ini (waktu lokal) sebagai epoch."""
    d = datetime.fromtimestamp(now or time.time()).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "month":
        d = d.replace(day=1)
    return d.timestamp()


_COST_ROWS: tuple[Any, list[dict[str, Any]]] = (None, [])  # (path, mtime, ukuran) -> baris yang sudah dibaca


def cost_rows() -> list[dict[str, Any]]:
    """Baris catatan biaya yang sah (baris rusak dilewati). Hanya dibaca ulang kalau filenya berubah: batas biaya
    diperiksa di tiap pesan dan dasbor memakainya beberapa kali sekaligus. Isinya jangan diubah pemanggil."""
    global _COST_ROWS
    try:
        st = COST_LOG.stat()
        key = (str(COST_LOG), st.st_mtime_ns, st.st_size)
        if _COST_ROWS[0] == key:
            return _COST_ROWS[1]
        lines = COST_LOG.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
            row["t"], row["cost"] = float(row["t"]), float(row["cost"])
        except (ValueError, KeyError, TypeError):
            continue
        rows.append(row)
    _COST_ROWS = (key, rows)
    return rows


def spent_since(start: float, rows: list[dict[str, Any]] | None = None) -> float:
    return sum(r["cost"] for r in (cost_rows() if rows is None else rows) if r["t"] >= start)


def budget_caps() -> dict[str, float]:
    """Batas tersimpan (/budget day 5, /budget month 50); CCMINI_BUDGET_DAY / CCMINI_BUDGET_MONTH menimpanya."""
    prefs, caps = load_prefs(), {}
    for period in ("day", "month"):
        raw = os.environ.get(f"CCMINI_BUDGET_{period.upper()}") or prefs.get(f"budget_{period}")
        with contextlib.suppress(TypeError, ValueError):
            v = float(raw)
            if v > 0 and v == v and v != float("inf"):
                caps[period] = v
    return caps


def budget_status(now: float | None = None) -> list[dict[str, Any]]:
    """[{period, cap, spent, pct, start}] untuk tiap batas yang dipasang."""
    caps = budget_caps()
    if not caps:
        return []
    rows, out = cost_rows(), []
    for period, cap in caps.items():
        start = period_start(period, now)
        spent = spent_since(start, rows)
        out.append({"period": period, "cap": cap, "spent": spent, "pct": spent / cap * 100, "start": start})
    return out


def period_word(period: str) -> str:
    return T("today", "hari ini") if period == "day" else T("this month", "bulan ini")


def budget_over(now: float | None = None, running: float = 0.0) -> str:
    """Pesan penolakan kalau salah satu batas sudah habis, "" kalau belum. running: cost of turns that are still
    running, which isn't in the log yet."""
    for st in budget_status(now):
        st["spent"] += running
        if st["spent"] >= st["cap"]:
            when = T("tomorrow", "besok") if st["period"] == "day" else T("next month", "bulan depan")
            return T(f"The ${st['cap']:g} limit for {period_word(st['period'])} is used up (spent ${st['spent']:.2f}). "
                     f"It resets {when}; raise it with /budget {st['period']} <amount> or turn it off with "
                     f"/budget {st['period']} off.",
                     f"Batas ${st['cap']:g} untuk {period_word(st['period'])} sudah habis (terpakai ${st['spent']:.2f}). "
                     f"Batas ini mulai lagi {when}; naikkan dengan /budget {st['period']} <jumlah> atau matikan dengan "
                     f"/budget {st['period']} off.")
    return ""


BUDGET_CHECK_EVERY = 3.0  # seconds between looks at the running cost when no step finishes in between


def stop_cause(ui: Any) -> str:
    """Why a goal is paused after its turn was stopped."""
    return T("spending limit", "batas biaya") if ui.budget_stop else T("stopped by user", "dihentikan user")


async def running_cost(ui: Any) -> float:
    """What Claude has spent since the last finished turn, sub-agents included. The engine keeps count while it works
    ("get_usage", a local request without an API call; the SDK has no method for it yet)."""
    query = getattr(ui.client, "_query", None)
    if query is None or not hasattr(query, "_send_control_request"):
        return 0.0
    r = await asyncio.wait_for(query._send_control_request({"subtype": "get_usage"}), 10)
    return max(float(r["session"]["total_cost_usd"]) - ui.cost_offset - ui.cost_proc, 0.0)


async def budget_watch(ui: Any) -> None:
    """The daily and monthly limits (/budget) and the GUI's shared --budget, while Claude is working: a turn can take
    hundreds of steps (/goal), so the cost is checked after every step and the turn stops once a limit is used up."""
    failed, stopped = 0, set()  # stopped: background agents already told to stop
    ui.budget_step = asyncio.Event()  # belongs to this event loop
    while failed < 3:  # an engine without this request: the limits are then checked between turns only
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(ui.budget_step.wait(), BUDGET_CHECK_EVERY)
        ui.budget_step.clear()
        agents = [t for t in ui.running_bg() if t.kind == "agent" and t.id not in stopped]  # shell commands cost nothing
        app = getattr(ui, "app", None)
        checking = ui.fg_active and ui.quiet_turn  # a local /goal status check
        if not (ui.cli_busy or agents) or checking or not (budget_caps() or (app is not None and app.args.budget)):
            continue
        try:
            ui.cost_live = await running_cost(ui)
            failed = 0
        except asyncio.CancelledError:
            raise
        except Exception as e:
            failed += 1
            LOG.warning("biaya berjalan tidak terbaca: %s: %s", type(e).__name__, e)
            continue
        live = ui.cost_live if app is None else sum(sl.ui.cost_live for sl in app.slots.values())
        over = budget_over(running=live)
        if not over:
            continue
        ui.budget_reason = over
        if agents:
            stopped.update(t.id for t in agents)
            await ui.say(T(f"[red]✗ Background agents stopped:[/] {rich_escape(over)}",
                           f"[red]✗ Agent background dihentikan:[/] {rich_escape(over)}"))
            await stop_bg(ui.client, ui, agents)
        if ui.cli_busy and not ui.budget_stop:
            LOG.info("batas biaya habis di tengah giliran: dihentikan")
            ui.budget_stop = over
            if ui.fg_active:
                ui.interrupt_turn()
            else:
                ui.interrupt_auto()


def budget_after_turn(ui: Any) -> None:
    """Sesudah tiap giliran: peringatan sekali di 80%, dan pemberitahuan sekali saat batasnya habis."""
    with contextlib.suppress(Exception):
        for st in budget_status():
            level = "over" if st["pct"] >= 100 else "warn" if st["pct"] >= BUDGET_WARN_AT else ""
            key = (st["period"], st["start"], level)
            if not level or key in _BUDGET_SAID:
                continue
            _BUDGET_SAID.add(key)
            if level == "over":
                _BUDGET_SAID.add((st["period"], st["start"], "warn"))
                text = T(f"The ${st['cap']:g} limit for {period_word(st['period'])} is used up (${st['spent']:.2f}). "
                         "New messages are refused until it resets or you change it with /budget.",
                         f"Batas ${st['cap']:g} untuk {period_word(st['period'])} sudah habis (${st['spent']:.2f}). "
                         "Pesan baru ditolak sampai batasnya mulai lagi atau kamu ubah dengan /budget.")
                if not ui.budget_stop:  # the turn was stopped for this: its last line says so
                    console.print(f"[red]✗ {text}[/]")
            else:
                text = T(f"{st['pct']:.0f}% of the ${st['cap']:g} limit for {period_word(st['period'])} is used "
                         f"(${st['spent']:.2f}).",
                         f"{st['pct']:.0f}% dari batas ${st['cap']:g} untuk {period_word(st['period'])} sudah terpakai "
                         f"(${st['spent']:.2f}).")
                console.print(f"[yellow]⚠ {text}[/]")
            phone_notify(ui, "budget", text)


def budget_lines() -> list[str]:
    out = []
    for st in budget_status():
        color = "red" if st["pct"] >= 100 else "yellow" if st["pct"] >= BUDGET_WARN_AT else "green"
        filled = min(int(round(st["pct"] / 100 * 20)), 20)
        out.append(f"  {period_word(st['period']).capitalize():<12} [{color}]{'█' * filled}[/][dim]{'░' * (20 - filled)}[/] "
                   f"${st['spent']:.2f} / ${st['cap']:g} [dim]({st['pct']:.0f}%)[/]")
    return out


def budget_command(ui: Any, arg: str) -> None:
    """/budget · /budget day 5 · /budget month 50 · /budget day off"""
    words = arg.lower().replace("$", "").split()
    if not words:
        lines = budget_lines()
        if lines:
            console.print(T("[bold]Spending limits on this computer:[/]", "[bold]Batas biaya di komputer ini:[/]"))
            for line in lines:
                console.print(line)
        else:
            console.print(T("No daily or monthly spending limit is set.", "Belum ada batas biaya harian atau bulanan."))
        if ui.args.budget:
            console.print(T(f"[dim]This session: ${ui.cost_total:.4f} of --budget ${ui.args.budget}[/]",
                            f"[dim]Sesi ini: ${ui.cost_total:.4f} dari --budget ${ui.args.budget}[/]"))
        console.print(T("[dim]Set one: /budget day 5 · /budget month 50 · remove: /budget day off. The limits count every "
                        "session on this computer (terminal, GUI, -p) from the local cost log.[/]",
                        "[dim]Pasang: /budget day 5 · /budget month 50 · hapus: /budget day off. Batas ini menghitung semua "
                        "sesi di komputer ini (terminal, GUI, -p) dari catatan biaya lokal.[/]"))
        return
    period = BUDGET_PERIODS.get(words[0])
    if period is None or len(words) != 2:
        console.print(T("[yellow]Usage: /budget day <amount> · /budget month <amount> · /budget day off[/]",
                        "[yellow]Cara pakai: /budget day <jumlah> · /budget month <jumlah> · /budget day off[/]"))
        return
    if words[1] in BUDGET_OFF_WORDS:
        save_pref(f"budget_{period}", None)
        console.print(T(f"[green]✓ No limit for {period_word(period)} any more.[/]",
                        f"[green]✓ Batas untuk {period_word(period)} dihapus.[/]"))
        return
    try:
        amount = float(words[1])
        if not (0 < amount < float("inf")):
            raise ValueError
    except ValueError:
        console.print(T(f"[yellow]{rich_escape(words[1])} isn't an amount above 0 (e.g. /budget {period} 5).[/]",
                        f"[yellow]{rich_escape(words[1])} bukan angka di atas 0 (mis. /budget {period} 5).[/]"))
        return
    save_pref(f"budget_{period}", amount)
    spent = spent_since(period_start(period))
    console.print(T(f"[green]✓ Limit for {period_word(period)}: ${amount:g}[/] [dim](spent so far: ${spent:.2f}; a warning at "
                    f"{BUDGET_WARN_AT}%, new messages refused at 100%)[/]",
                    f"[green]✓ Batas untuk {period_word(period)}: ${amount:g}[/] [dim](terpakai sejauh ini: ${spent:.2f}; "
                    f"peringatan di {BUDGET_WARN_AT}%, pesan baru ditolak di 100%)[/]"))
    if os.environ.get(f"CCMINI_BUDGET_{period.upper()}"):
        console.print(T(f"[dim]Note: CCMINI_BUDGET_{period.upper()} is set and overrides the saved limit.[/]",
                        f"[dim]Catatan: CCMINI_BUDGET_{period.upper()} terpasang dan menimpa batas tersimpan.[/]"))


# --- catatan biaya: dijaga tetap kecil ---
COST_LOG_MAX = 2 * 1024 * 1024  # byte; di atas ini baris lama dibuang
COST_LOG_KEEP_DAYS = 400  # /cost dan dasbor hanya membaca 30 hari; setahun lebih disimpan untuk jaga-jaga
COST_LOG_KEEP_LINES = 20_000


def trim_cost_log(now: float | None = None, max_bytes: int = COST_LOG_MAX) -> bool:
    """usage.jsonl melewati batas ukuran: buang baris yang lebih tua dari COST_LOG_KEEP_DAYS, lalu (kalau masih
    terlalu besar) sisakan baris terbaru saja. Ditulis ke file sementara lalu ditukar, jadi tidak pernah setengah jadi."""
    try:
        if COST_LOG.stat().st_size <= max_bytes:
            return False
        lines = COST_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    cutoff = (now or time.time()) - COST_LOG_KEEP_DAYS * 86400
    kept = []
    for line in lines:
        try:
            if float(json.loads(line)["t"]) >= cutoff:
                kept.append(line)
        except (ValueError, KeyError, TypeError):
            continue
    kept = kept[-COST_LOG_KEEP_LINES:]
    while kept and sum(len(x) + 1 for x in kept) > max_bytes:
        kept = kept[len(kept) // 4 + 1:]
    try:
        tmp = COST_LOG.with_name(COST_LOG.name + ".new")
        tmp.write_text("".join(x + "\n" for x in kept), encoding="utf-8")
        os.replace(tmp, COST_LOG)
    except OSError:
        return False
    return True


# --- token cache: berapa banyak input yang dibaca dari cache, dan kira-kira berapa hematnya ---
def price_in(model: str) -> float:
    """Harga input per juta token dari keterangan model ("$4/$20 per Mtok" -> 4.0); 0 kalau tidak diketahui."""
    m = re.search(r"\$([\d.]+)\s*/", model_price(model) or "")
    with contextlib.suppress(ValueError):
        return float(m.group(1)) if m else 0.0
    return 0.0


CACHE_WRITE_SHARE = 1.25  # menulis ke prompt cache (5 menit) ditagih 125% harga input


def cache_saving(rows: list[dict[str, Any]]) -> float:
    """Perkiraan hemat dolar karena prompt cache, dibanding semua token itu ditagih harga input biasa: baca cache jauh
    lebih murah (5-10% harga input, tergantung modelnya), dikurangi biaya tambahan saat menulis ke cache."""
    saved = 0.0
    for r in rows:
        with contextlib.suppress(TypeError, ValueError):
            model = str(r.get("model") or "")
            saved += price_in(model) / 1e6 * (int(r.get("cr") or 0) * (1 - cache_read_share(model))
                                              - int(r.get("cw") or 0) * (CACHE_WRITE_SHARE - 1))
    return max(saved, 0.0)


def cache_stats(days: int = 30, now: float | None = None) -> dict[str, Any]:
    """Token input 30 hari terakhir: baru, ditulis ke cache, dibaca dari cache; porsi cache dan perkiraan hemat."""
    now = now or time.time()
    fresh = written = read = 0
    rows = [r for r in cost_rows() if r["t"] >= now - days * 86400]
    for r in rows:
        with contextlib.suppress(TypeError, ValueError):
            fresh += int(r.get("in") or 0)
            written += int(r.get("cw") or 0)
            read += int(r.get("cr") or 0)
    total = fresh + written + read
    return {"input": fresh, "written": written, "read": read, "total": total,
            "share": round(read / total * 100, 1) if total else 0.0, "saved": round(cache_saving(rows), 4)}


def cache_line() -> str:
    c = cache_stats()
    if not c["total"]:
        return ""
    return T(f"[dim]Cache (30 days): {c['share']:.0f}% of input tokens were read from the cache "
             f"({fmt_tokens(c['read'])} of {fmt_tokens(c['total'])})"
             + (f" · saved about ${c['saved']:.2f}" if c["saved"] >= 0.005 else "") + "[/]",
             f"[dim]Cache (30 hari): {c['share']:.0f}% token input dibaca dari cache "
             f"({fmt_tokens(c['read'])} dari {fmt_tokens(c['total'])})"
             + (f" · hemat sekitar ${c['saved']:.2f}" if c["saved"] >= 0.005 else "") + "[/]")


# --- notifikasi ke ponsel: ntfy, Telegram, atau webhook biasa ---
NOTIFY_TIMEOUT = 10
NOTIFY_EVENTS = ("done", "ask", "event", "budget")


def notify_target() -> str:
    return (os.environ.get("CCMINI_NOTIFY_URL") or str(load_prefs().get("notify_url") or "")).strip()


def notify_parse(raw: str) -> dict[str, str] | None:
    """Alamat notifikasi -> {"kind", "url", ...}; None kalau bentuknya tidak dikenal.
    ntfy:topik · https://ntfy.sh/topik (atau server ntfy sendiri) · telegram:<token bot>/<chat id> · URL webhook."""
    raw = (raw or "").strip()
    low = raw.lower()
    if low.startswith("ntfy:") and not low.startswith("ntfy://"):
        topic = raw[5:].strip().strip("/")
        return {"kind": "ntfy", "url": "https://ntfy.sh/", "topic": topic} if re.fullmatch(r"[\w-]{1,64}", topic) else None
    if low.startswith(("email:", "mailto:")):  # e-mail through the SMTP server in CCMINI_SMTP_URL
        to = raw.split(":", 1)[1].strip()
        return {"kind": "email", "url": "", "to": to} if re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", to) else None
    if low.startswith("telegram:"):
        token, _, chat = raw[9:].strip().rpartition("/")
        if re.fullmatch(r"\d+:[\w-]{20,}", token) and re.fullmatch(r"-?\d+|@\w+", chat):
            return {"kind": "telegram", "url": f"https://api.telegram.org/bot{token}/sendMessage", "chat": chat}
        return None
    try:
        u = urllib.parse.urlsplit(raw)
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    host, path = u.hostname.lower(), u.path.strip("/")
    if host == "ntfy.sh" or host.startswith("ntfy."):
        if not re.fullmatch(r"[\w-]{1,64}", path):
            return None
        return {"kind": "ntfy", "url": f"{u.scheme}://{u.netloc}/", "topic": path}
    if host == "hooks.slack.com":
        return {"kind": "slack", "url": raw}
    if host in ("discord.com", "discordapp.com") and "/api/webhooks/" in u.path:
        return {"kind": "discord", "url": raw}
    return {"kind": "webhook", "url": raw}


def notify_label(raw: str) -> str:
    """Alamat untuk ditampilkan: tanpa topik, token, atau path (itu rahasianya)."""
    p = notify_parse(raw)
    if p is None:
        return T("(not a valid address)", "(alamat tidak sah)")
    if p["kind"] == "email":
        user, _, dom = p["to"].partition("@")
        return f"e-mail ({user[:2]}…@{dom})"
    host = urllib.parse.urlsplit(p["url"]).hostname or "?"
    return {"ntfy": f"ntfy ({host})", "telegram": "Telegram", "slack": "Slack", "discord": "Discord"}.get(p["kind"], f"webhook ({host})")


def notify_send(raw: str, title: str, text: str, event: str = "event") -> str:
    """Kirim satu notifikasi. "" kalau terkirim, kalau tidak pesan salahnya (tanpa alamat lengkapnya)."""
    p = notify_parse(raw)
    if p is None:
        return T("the address isn't valid", "alamatnya tidak sah")
    if p["kind"] == "email":
        return email_send(p["to"], title, text)
    if p["kind"] == "ntfy":
        body: dict[str, Any] = {"topic": p["topic"], "title": title, "message": text,
                                "tags": [{"done": "white_check_mark", "ask": "lock", "budget": "moneybag"}.get(event, "bell")]}
    elif p["kind"] == "telegram":
        body = {"chat_id": p["chat"], "text": f"{title}\n{text}", "disable_web_page_preview": True}
    elif p["kind"] == "slack":
        body = {"text": f"*{title}*\n{text}"}
    elif p["kind"] == "discord":
        body = {"content": f"**{title}**\n{text}"[:1900]}
    else:
        body = {"source": "claude-code-mini", "event": event, "title": title, "text": text, "message": text}
    import urllib.error
    import urllib.request

    req = urllib.request.Request(p["url"], data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "claude-code-mini"})
    try:
        with urllib.request.urlopen(req, timeout=NOTIFY_TIMEOUT) as resp:
            return "" if 200 <= resp.status < 300 else f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except (OSError, ValueError) as e:
        return clip(oneline(str(getattr(e, "reason", e)) or type(e).__name__), 120)


def smtp_settings() -> dict[str, Any] | None:
    """CCMINI_SMTP_URL=smtps://user:password@smtp.example.com:465 (or smtp://…:587 for STARTTLS) -> settings; None if unset
    or malformed. CCMINI_SMTP_FROM overrides the sender (default: the user name when it is an address)."""
    raw = os.environ.get("CCMINI_SMTP_URL", "").strip()
    if not raw:
        return None
    try:
        u = urllib.parse.urlsplit(raw)
        port = u.port
    except ValueError:
        return None
    if u.scheme not in ("smtp", "smtps") or not u.hostname:
        return None
    user = urllib.parse.unquote(u.username or "")
    sender = os.environ.get("CCMINI_SMTP_FROM", "").strip() or (user if "@" in user else f"claude-code-mini@{u.hostname}")
    return {"ssl": u.scheme == "smtps", "host": u.hostname, "port": port or (465 if u.scheme == "smtps" else 587),
            "user": user, "password": urllib.parse.unquote(u.password or ""), "from": sender}


def email_send(to: str, title: str, text: str) -> str:
    """One notification e-mail. "" when sent, otherwise what went wrong (never the password)."""
    s = smtp_settings()
    if s is None:
        return T("set CCMINI_SMTP_URL first, e.g. smtps://you%40gmail.com:app-password@smtp.gmail.com:465",
                 "atur CCMINI_SMTP_URL dulu, mis. smtps://kamu%40gmail.com:app-password@smtp.gmail.com:465")
    import smtplib
    import ssl
    from email.message import EmailMessage

    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = title, s["from"], to
    msg.set_content(text + "\n\n— claude-code-mini")
    try:
        ctx = ssl.create_default_context()
        if s["ssl"]:
            server: Any = smtplib.SMTP_SSL(s["host"], s["port"], timeout=NOTIFY_TIMEOUT, context=ctx)
        else:
            server = smtplib.SMTP(s["host"], s["port"], timeout=NOTIFY_TIMEOUT)
        with server:
            if not s["ssl"]:
                server.ehlo()
                if server.has_extn("starttls"):
                    server.starttls(context=ctx)
                    server.ehlo()
                elif s["user"] and s["host"] not in ("localhost", "127.0.0.1", "::1"):
                    return T("the server offers no STARTTLS; refusing to send the password unencrypted",
                             "server tidak menawarkan STARTTLS; kata sandi tidak dikirim tanpa enkripsi")
            if s["user"]:
                server.login(s["user"], s["password"])
            server.send_message(msg)
        return ""
    except smtplib.SMTPAuthenticationError:
        return T("the SMTP server rejected the user name or password", "server SMTP menolak nama user atau kata sandinya")
    except (smtplib.SMTPException, OSError, ValueError) as e:
        return clip(oneline(str(e) or type(e).__name__), 120)


def phone_notify(ui: Any, event: str, text: str) -> None:
    """Notifikasi ke ponsel di latar (tidak pernah menunda atau menggagalkan giliran). Isinya hanya nama folder dan
    status: tidak ada isi pesan, kode, atau command."""
    raw = notify_target()
    if not raw or os.environ.get("CCMINI_NO_NOTIFY"):
        return
    name = ""
    with contextlib.suppress(Exception):
        name = ui.repo.name
    title = "claude-code-mini" + (f" · {name}" if name else "")

    def work() -> None:
        err = notify_send(raw, title, text, event)
        if err:
            LOG.warning("notifikasi ponsel gagal: %s", err)

    threading.Thread(target=work, daemon=True, name="ccmini-notify").start()


def notify_command(ui: Any, arg: str) -> None:
    """/notify · /notify <alamat> · /notify test · /notify off"""
    word = arg.strip()
    low = word.lower()
    cur = notify_target()
    if not word:
        if cur:
            console.print(T(f"Phone notifications go to [bold]{rich_escape(notify_label(cur))}[/]"
                            + (" [dim](from CCMINI_NOTIFY_URL)[/]" if os.environ.get("CCMINI_NOTIFY_URL") else ""),
                            f"Notifikasi ponsel dikirim ke [bold]{rich_escape(notify_label(cur))}[/]"
                            + (" [dim](dari CCMINI_NOTIFY_URL)[/]" if os.environ.get("CCMINI_NOTIFY_URL") else "")))
            console.print(T("[dim]/notify test sends one now · /notify off turns it off[/]",
                            "[dim]/notify test mengirim satu sekarang · /notify off mematikannya[/]"))
        else:
            console.print(T("Phone notifications are off.", "Notifikasi ponsel belum dipasang."))
        console.print(T("[dim]Set an address: /notify ntfy:my-secret-topic (the free ntfy app) · /notify telegram:<bot token>/<chat id> "
                        "· /notify https://… (Slack, Discord or any webhook that takes JSON) · /notify email:you@example.com "
                        "(needs CCMINI_SMTP_URL).\nYou get a message when a turn "
                        f"of {BELL_AFTER}s or more finishes, when Claude needs your permission, when an API limit resets, when CI "
                        "or a background run ends, and when a spending limit is reached. It carries the folder name and the "
                        "status only, never your messages or code.[/]",
                        "[dim]Pasang alamat: /notify ntfy:topik-rahasia-saya (aplikasi ntfy, gratis) · /notify telegram:<token bot>/<chat id> "
                        "· /notify https://… (Slack, Discord, atau webhook apa pun yang menerima JSON) · /notify email:kamu@contoh.com "
                        "(perlu CCMINI_SMTP_URL).\nKamu dikabari saat giliran "
                        f"yang berjalan {BELL_AFTER} detik atau lebih selesai, saat Claude butuh izin, saat limit API reset, saat CI "
                        "atau tugas latar selesai, dan saat batas biaya tercapai. Isinya hanya nama folder dan status, "
                        "tidak pernah pesan atau kodemu.[/]"))
        return
    if low in ("off", "mati", "none", "hapus", "remove"):
        save_pref("notify_url", None)
        console.print(T("[green]✓ Phone notifications are off.[/]", "[green]✓ Notifikasi ponsel dimatikan.[/]"))
        return
    if low in ("test", "tes", "coba"):
        if not cur:
            console.print(T("[yellow]Set an address first, e.g. /notify ntfy:my-secret-topic[/]",
                            "[yellow]Pasang alamatnya dulu, mis. /notify ntfy:topik-rahasia-saya[/]"))
            return
        err = notify_send(cur, f"claude-code-mini · {ui.repo.name}", T("Test: notifications work.", "Tes: notifikasi berfungsi."), "event")
        console.print(T(f"[red]✗ Couldn't send it: {rich_escape(err)}[/]", f"[red]✗ Tidak terkirim: {rich_escape(err)}[/]") if err
                      else T(f"[green]✓ Sent to {rich_escape(notify_label(cur))}.[/] Check your phone.",
                             f"[green]✓ Terkirim ke {rich_escape(notify_label(cur))}.[/] Cek ponselmu."))
        return
    if notify_parse(word) is None:
        console.print(T("[yellow]That isn't an address I can send to.[/] Use ntfy:<topic>, telegram:<bot token>/<chat id>, "
                        "email:<address> or an http(s) webhook URL.",
                        "[yellow]Alamat itu tidak bisa dipakai.[/] Gunakan ntfy:<topik>, telegram:<token bot>/<chat id>, "
                        "email:<alamat>, atau URL webhook http(s)."))
        return
    if notify_parse(word)["kind"] == "email" and smtp_settings() is None:  # type: ignore[index]
        console.print(T("[yellow]E-mail needs an SMTP server:[/] set CCMINI_SMTP_URL, e.g. "
                        "smtps://you%40gmail.com:app-password@smtp.gmail.com:465 [dim](saved anyway; /notify test once it's set)[/]",
                        "[yellow]E-mail perlu server SMTP:[/] atur CCMINI_SMTP_URL, mis. "
                        "smtps://kamu%40gmail.com:app-password@smtp.gmail.com:465 [dim](tetap disimpan; /notify test setelah diatur)[/]"))
    save_pref("notify_url", word)
    with contextlib.suppress(OSError):
        PREFS_FILE.chmod(0o600)  # alamatnya memuat topik / token: hanya pemiliknya yang boleh membaca
    console.print(T(f"[green]✓ Phone notifications go to {rich_escape(notify_label(word))}.[/] [dim]Try it: /notify test[/]",
                    f"[green]✓ Notifikasi ponsel dikirim ke {rich_escape(notify_label(word))}.[/] [dim]Coba: /notify test[/]"))
    if word.lower().startswith("http://"):
        console.print(T("[yellow]⚠ That address is plain HTTP: anyone on the network path can read the notifications.[/]",
                        "[yellow]⚠ Alamat itu HTTP biasa: siapa pun di jalur jaringan bisa membaca notifikasinya.[/]"))


# --- kode QR (untuk membuka GUI di ponsel): penyandi kecil, mode byte, koreksi galat L, versi 1-9 ---
# (ec per blok, blok, data per blok) untuk tingkat L; kapasitas versi 9 = 230 byte, cukup untuk URL ber-token.
_QR_L = {1: (7, 1, 19), 2: (10, 1, 34), 3: (15, 1, 55), 4: (20, 1, 80), 5: (26, 1, 108), 6: (18, 2, 68),
         7: (20, 2, 78), 8: (24, 2, 97), 9: (30, 2, 116)}
_QR_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
             9: [6, 26, 46]}
_QR_EXP, _QR_LOG = [0] * 512, [0] * 256


def _qr_tables() -> None:
    if _QR_EXP[0]:
        return
    x = 1
    for i in range(255):
        _QR_EXP[i], _QR_LOG[x] = x, i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        _QR_EXP[i] = _QR_EXP[i - 255]


def _qr_ec(data: list[int], n: int) -> list[int]:
    """n codeword Reed-Solomon untuk satu blok data."""
    _qr_tables()
    gen = [1]
    for i in range(n):
        nxt = [0] * (len(gen) + 1)
        for j, g in enumerate(gen):
            nxt[j] ^= g
            if g:
                nxt[j + 1] ^= _QR_EXP[_QR_LOG[g] + i]
        gen = nxt
    rem = [0] * n
    for b in data:
        factor = b ^ rem[0]
        rem = rem[1:] + [0]
        if factor:
            for j in range(n):
                if gen[j + 1]:
                    rem[j] ^= _QR_EXP[_QR_LOG[gen[j + 1]] + _QR_LOG[factor]]
    return rem


def _qr_penalty(m: list[list[bool]]) -> int:
    n, score = len(m), 0
    for rows in (m, [list(col) for col in zip(*m)]):
        for row in rows:
            run, prev = 0, None
            for v in row:
                if v == prev:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run, prev = 1, v
            bits = "".join("1" if v else "0" for v in row)
            score += 40 * (bits.count("10111010000") + bits.count("00001011101"))
    for y in range(n - 1):
        for x in range(n - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                score += 3
    dark = sum(v for row in m for v in row)
    score += 10 * (abs(dark * 20 - n * n * 10) // (n * n))
    return score


def qr_matrix(text: str) -> list[list[bool]] | None:
    """Modul kode QR (True = gelap) untuk teks ini, atau None kalau terlalu panjang (lebih dari 230 byte)."""
    data = text.encode("utf-8")
    ver = next((v for v, (_, blocks, per) in _QR_L.items() if 12 + 8 * len(data) <= blocks * per * 8), None)
    if ver is None:
        return None
    ec, blocks, per = _QR_L[ver]
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in range(7, -1, -1)]
    for b in data:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    cap = blocks * per * 8
    bits += [0] * min(4, cap - len(bits))
    bits += [0] * (-len(bits) % 8)
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(cap // 8 - len(words))]
    chunks = [words[i * per:(i + 1) * per] for i in range(blocks)]
    eccs = [_qr_ec(c, ec) for c in chunks]
    stream = [c[i] for i in range(per) for c in chunks] + [e[i] for i in range(ec) for e in eccs]
    n = 17 + 4 * ver
    mod = [[False] * n for _ in range(n)]
    fn = [[False] * n for _ in range(n)]

    def put(x: int, y: int, dark: bool) -> None:
        if 0 <= x < n and 0 <= y < n:
            mod[y][x], fn[y][x] = dark, True

    for i in range(n):  # garis timing
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):  # pola pencari + pemisah
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                d = max(abs(dx), abs(dy))
                put(cx + dx, cy + dy, d not in (2, 4))
    pos = _QR_ALIGN[ver]
    for ax in pos:  # pola penyelaras (yang menimpa pola pencari dilewati)
        for ay in pos:
            if (ax, ay) in ((6, 6), (6, n - 7), (n - 7, 6)):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    put(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)

    def format_bits(mask: int) -> None:
        val = (1 << 3) | mask  # tingkat L = 01
        rem = val
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        code = ((val << 10) | rem) ^ 0x5412
        bit = lambda i: (code >> i) & 1 == 1
        for i in range(6):
            put(8, i, bit(i))
        put(8, 7, bit(6))
        put(8, 8, bit(7))
        put(7, 8, bit(8))
        for i in range(9, 15):
            put(14 - i, 8, bit(i))
        for i in range(8):
            put(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            put(8, n - 15 + i, bit(i))
        put(8, n - 8, True)

    format_bits(0)  # tempatnya dipesan dulu; isinya ditulis ulang setelah mask dipilih
    if ver >= 7:
        rem = ver
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        code = (ver << 12) | rem
        for i in range(18):
            dark = (code >> i) & 1 == 1
            a, b = n - 11 + i % 3, i // 3
            put(a, b, dark)
            put(b, a, dark)
    i, total = 0, len(stream) * 8
    for right in range(n - 1, 0, -2):  # isi data: zig-zag dari kanan bawah, dua kolom sekali jalan
        if right <= 6:
            right -= 1
        for vert in range(n):
            for j in range(2):
                x = right - j
                up = ((right + 1) & 2) == 0
                y = n - 1 - vert if up else vert
                if not fn[y][x] and i < total:
                    mod[y][x] = (stream[i >> 3] >> (7 - (i & 7))) & 1 == 1
                    i += 1
    masks = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
             lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
             lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
             lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0]
    best: tuple[int, list[list[bool]]] | None = None
    base = [row[:] for row in mod]
    for k, f in enumerate(masks):
        mod = [[base[y][x] ^ (not fn[y][x] and f(x, y)) for x in range(n)] for y in range(n)]
        format_bits(k)
        score = _qr_penalty(mod)
        if best is None or score < best[0]:
            best = (score, mod)
    return best[1] if best else None


def qr_text(text: str, indent: str = "") -> str:
    """Kode QR sebagai teks terminal (dua baris modul per baris teks, dengan tepi kosong), "" kalau tidak muat."""
    m = qr_matrix(text)
    if m is None:
        return ""
    n, quiet = len(m), 2
    get = lambda x, y: 0 <= x < n and 0 <= y < n and m[y][x]
    out = []
    for y in range(-quiet, n + quiet, 2):
        row = ""
        for x in range(-quiet, n + quiet):
            top, bottom = get(x, y), get(x, y + 1)
            row += "█" if top and bottom else "▀" if top else "▄" if bottom else " "
        out.append(indent + row)
    return "\n".join(out)

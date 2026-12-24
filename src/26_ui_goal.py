class UIGoalMixin:
    """Bagian UI: /goal (jawaban Claude Code diterjemahkan, umpan balik pemeriksa, jeda) dan notifikasi mesin."""

    # ---------- goal (/goal) ----------
    def goal_line(self, text: str, style: str = "cyan") -> None:
        """Satu baris status goal, aman dicetak saat spinner aktif (pola yang sama dengan print_bg)."""
        self.spin_stop()
        console.print(Text(text, style=style))
        self.spin_start(self.current_tool)

    def goal_cond(self, cond: str) -> str:
        return clip(oneline(cond), 160)

    def on_goal_reply(self, text: str) -> bool:
        """Terjemahkan jawaban lokal /goal dari Claude Code. Return False kalau teks ini bukan jawaban /goal."""
        cmd, why = self.goal_cmd, self.goal_why
        head = text.strip()
        g = self.goal
        if head.startswith(("Goal condition is limited", "/goal is only available", "/goal can't run")):
            if cmd is None:
                return False
            self.goal_cmd = self.goal_why = None  # kondisi > 4000 karakter, folder belum dipercaya, hooks dimatikan
            if cmd == "set":
                self.goal_refused = True
            self.goal_line(T(f"⚠ {'Goal not set' if cmd == 'set' else '/goal refused'}: {clip(oneline(head), 400)}",
                             f"⚠ {'Goal tidak diset' if cmd == 'set' else '/goal ditolak'}: {clip(oneline(head), 400)}"), "yellow")
            return True
        if cmd == "set":
            if not head.startswith("Goal set:"):
                return False  # teks lain (mis. jawaban giliran otomatis yang masih jalan): tampilkan biasa, tetap tunggu
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal set:"):].strip()
            self.goal = Goal(condition=cond, cost_at_set=self.cost_total)
            self.goal_line(T(f"🎯 Goal set: {cond}", f"🎯 Goal ditetapkan: {cond}"), "bold cyan")
            if not self.goal_explained:
                self.goal_explained = True
                console.print(Text(T("   Claude starts working on it right away. Each time it wants to stop, a checker (a small "
                                     "model, billed per check) evaluates the condition — also after your later messages. "
                                     "Esc = pause · /goal = status · /goal clear = cancel.",
                                     "   Claude langsung mengerjakannya. Tiap kali ia mau berhenti, pemeriksa (model kecil, kena "
                                     "biaya per cek) menilai kondisinya — juga setelah pesan-pesanmu berikutnya. "
                                     "Esc = jeda · /goal = status · /goal clear = batal."), style="dim"))
                console.print(Text(T("   The checker only reads the conversation: write a condition that can be proven from "
                                     "Claude's output (e.g. `pytest` exits 0, `git status` is clean) and bound it, e.g. \"or stop "
                                     "after 20 turns\" — there is no built-in turn limit.",
                                     "   Pemeriksa cuma membaca percakapan: tulis kondisi yang bisa dibuktikan dari output Claude "
                                     "(mis. `pytest` exit 0, `git status` bersih) dan batasi, mis. \"atau berhenti setelah "
                                     "20 giliran\" — tidak ada batas giliran bawaan."), style="dim"))
            return True
        if head.startswith("Goal active:"):
            self.goal_cmd = self.goal_why = None
            cond, turns, reason = parse_goal_active(head)
            fresh = False
            if g is None or not same_goal(g.condition, cond):  # Claude Code = sumber kebenaran
                lg = self.last_goal
                if lg and same_goal(lg.condition, cond):  # tadi dianggap selesai/dibuang -> hidupkan lagi, hitungan tetap
                    g, self.goal, self.last_goal = lg, lg, None
                    g.ended_at = g.ended_mono = g.cost_at_end = 0.0
                else:
                    g = self.goal = Goal(condition=cond, cost_at_set=self.cost_total)
                    fresh = True
            if len(cond) > len(g.condition):
                g.condition = cond  # versi lengkap (yang lokal mungkin terpotong)
            g.cli_turns = turns
            if reason:
                g.last_reason = reason
            last = clip(oneline(g.last_reason), 200) if g.last_reason else T("not evaluated yet", "belum dinilai")
            if why is None:  # diketik user: /goal
                self.goal_line(T(f"🎯 Goal active: {g.condition}", f"🎯 Goal aktif: {g.condition}"), "bold cyan")
                spent = max(self.cost_total - g.cost_at_set, 0.0)
                bits = [T(f"running {fmt_dur(time.monotonic() - g.set_at)}", f"berjalan {fmt_dur(time.monotonic() - g.set_at)}"),
                        T(f"checked {g.checks}x", f"dicek {g.checks}x"),
                        T(f"last check: {last}", f"cek terakhir: {last}"),
                        T(f"cost since set ${spent:.4f}", f"biaya sejak diset ${spent:.4f}")]
                if turns is not None and turns != g.checks:
                    bits.append(T(f"(Claude Code: {many(turns, 'turn')} evaluated)", f"(Claude Code: {turns} giliran dinilai)"))
                if g.paused:
                    bits.append(T(f"⏸ paused ({g.pause_cause})", f"⏸ dijeda ({g.pause_cause})"))
                if fresh:
                    bits.append(T("(only just recorded here: check count & duration start from zero)",
                                  "(baru tercatat di sini: hitungan cek & durasi mulai dari nol)"))
                console.print(Text("   " + " · ".join(bits), style="dim"))
            elif why == "auto_error":
                pass  # goal selamat dari error giliran otomatis; pesan user yang barusan melanjutkannya
            elif why in ("after_turn", "print"):
                g.paused, g.pause_cause = True, T("checker gave no verdict", "pemeriksa tidak menilai")
                self.goal_line(T("⏸ Goal still active: the turn ended without a checker verdict (checker failed/timed out?) "
                                 f"· last check: {last} · send a message to continue, /goal clear to cancel",
                                 "⏸ Goal masih aktif: giliran berakhir tanpa keputusan pemeriksa (pemeriksa gagal/timeout?) "
                                 f"· cek terakhir: {last} · kirim pesan untuk melanjutkan, /goal clear untuk membatalkan"), "yellow")
            elif why == "after_error":
                g.paused, g.pause_cause = True, "error"
                self.goal_line(T("⏸ Goal paused · the turn ended with an error · send a message to continue, "
                                 "/goal clear to cancel",
                                 "⏸ Goal dijeda · giliran berakhir karena error · kirim pesan untuk melanjutkan, "
                                 "/goal clear untuk membatalkan"), "yellow")
            elif why == "startup":
                self.goal_line(T(f"🎯 Active goal restored from this conversation: {self.goal_cond(g.condition)} "
                                 "(check count & duration start from zero)",
                                 f"🎯 Goal aktif dipulihkan dari percakapan ini: {self.goal_cond(g.condition)} "
                                 "(hitungan cek & durasi mulai dari nol)"), "cyan")
            elif why == "recovered":
                self.goal_line(T(f"🎯 Goal still active after reconnecting: {self.goal_cond(g.condition)} "
                                 "· send a message to continue",
                                 f"🎯 Goal masih aktif setelah sambung ulang: {self.goal_cond(g.condition)} "
                                 "· kirim pesan untuk melanjutkan"), "cyan")
            return True
        if head.startswith("Goal cleared:"):  # konfirmasi pembatalan, apa pun yang tercatat di sini
            self.goal_cmd = self.goal_why = None
            cond = head[len("Goal cleared:"):].strip()
            if g:
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
            self.goal_line(T(f"🎯 Goal cleared: {self.goal_cond(cond)}", f"🎯 Goal dibatalkan: {self.goal_cond(cond)}"), "cyan")
            return True
        if head.startswith("No goal set"):
            self.goal_cmd = self.goal_why = None
            stale = ""
            if g and (cmd == "clear" or why is None):  # Claude Code bilang tidak ada goal -> status lokal yang tersisa dibuang
                g.end(self.cost_total)
                self.last_goal, self.goal = g, None
                stale = T(" (the goal still recorded here was no longer active in Claude Code)",
                          " (goal yang masih tercatat di sini ternyata sudah tidak aktif di Claude Code)")
            if cmd == "clear":
                self.goal_line(T("No active goal.", "Tidak ada goal aktif.") + stale, "dim")
            elif why is None:  # diketik user: /goal
                lg = self.last_goal
                last = (T(f" Last goal: {self.goal_cond(lg.condition)} · ended {ago(lg.ended_at)} · "
                          f"{lg.stats(self.cost_total)}.",
                          f" Goal terakhir: {self.goal_cond(lg.condition)} · berakhir {ago(lg.ended_at)} · "
                          f"{lg.stats(self.cost_total)}.") if lg else "")
                console.print(Text(T(f"No active goal yet.{stale}{last} Usage: /goal <condition>",
                                     f"Belum ada goal aktif.{stale}{last} Pakai: /goal <kondisi>"), style="dim"))
            elif why in ("after_turn", "print"):
                if g:
                    self.goal_finish(inferred=False)
            elif why in ("after_error", "auto_error"):
                if g:
                    g.end(self.cost_total)
                    self.last_goal, self.goal = g, None
                    self.goal_failed = True
                    self.goal_line(T(f"✗ Goal cleared automatically by Claude Code after an error ({self.goal_err or 'error'}): "
                                     f"{self.goal_cond(g.condition)} · run /goal again to continue",
                                     f"✗ Goal dihapus otomatis oleh Claude Code setelah error ({self.goal_err or 'error'}): "
                                     f"{self.goal_cond(g.condition)} · jalankan /goal lagi untuk melanjutkan"), "red")
            elif why == "recovered":
                if g:
                    self.goal = None
                    self.goal_line(T(f"🎯 Goal lost after reconnecting: {self.goal_cond(g.condition)} "
                                     "· run /goal again if you still need it",
                                     f"🎯 Goal hilang setelah sambung ulang: {self.goal_cond(g.condition)} "
                                     "· jalankan /goal lagi kalau masih perlu"), "yellow")
            # why == "startup": tidak ada goal yang dipulihkan -> diam
            return True
        return False  # teks lain (mis. jawaban giliran otomatis yang masih jalan): tampilkan biasa, tetap tunggu jawaban /goal

    def goal_finish(self, inferred: bool) -> None:
        """Goal sudah tidak aktif lagi di Claude Code setelah giliran berjalan normal: tercapai atau dinilai mustahil."""
        g = self.goal
        if g is None:
            return
        g.end(self.cost_total)
        self.last_goal, self.goal = g, None
        self.goal_line(T(f"🎯 Goal ended: {self.goal_cond(g.condition)} · {g.stats(self.cost_total)}",
                         f"🎯 Goal berakhir: {self.goal_cond(g.condition)} · {g.stats(self.cost_total)}"), "bold cyan")
        console.print(Text(T("   the checker judged the condition met — or impossible to reach; see Claude's last answer above.",
                             "   pemeriksa menilai kondisinya terpenuhi — atau mustahil dicapai; lihat jawaban terakhir Claude di atas.")
                           + (T(" (inferred: the automatic turn ended without the checker objecting — type /goal to confirm)",
                                " (disimpulkan: giliran otomatis berakhir tanpa penolakan pemeriksa — ketik /goal untuk memastikan)")
                              if inferred else ""), style="dim"))

    def on_stop_feedback(self, text: str) -> None:
        """'Stop hook feedback:\\n[<kondisi>]: <alasan>' = pemeriksa goal menolak; Claude lanjut di giliran yang sama."""
        body = text[len("Stop hook feedback:"):].strip()
        self.goal_note = ""
        g = self.goal
        flat = oneline(body)
        reason = None
        if g:  # cocokkan dulu dengan kondisi yang diketahui (kondisi bisa mengandung "]:" / spasi berubah)
            prefix = "[" + oneline(g.condition) + "]:"
            if flat.startswith(prefix):
                reason = flat[len(prefix):].strip()
        if reason is None:
            m = re.match(r"\[(.*?)\]:\s*(.*)", body, re.S)  # bentuk berkurung: pemeriksa /goal (atau Stop hook command user)
            bracket, rest = (m.group(1).strip(), m.group(2).strip()) if m else (None, "")
            if bracket is not None and g and same_goal(g.condition, bracket):
                reason = rest  # kondisi panjang dipotong Claude Code jadi 500 karakter + "…"
            elif bracket is not None and g is None and self.last_goal and same_goal(self.last_goal.condition, bracket):
                g = self.goal = self.last_goal  # tadi dianggap selesai -> ternyata masih dinilai: hidupkan lagi
                self.last_goal = None
                g.ended_at = g.ended_mono = g.cost_at_end = 0.0
                reason = rest
                self.goal_line(T(f"🎯 Goal still active in Claude Code: {self.goal_cond(g.condition)}",
                                 f"🎯 Goal masih aktif di Claude Code: {self.goal_cond(g.condition)}"), "cyan")
            else:  # tanpa kurung, atau kurung yang bukan goal kita (mis. "[npm run lint]: ..." dari Stop hook user)
                self.goal_line(T(f"⚑ Stop hook feedback: {clip(flat, 300)}", f"⚑ Umpan balik Stop hook: {clip(flat, 300)}"), "yellow")
                if bracket is not None:
                    self.goal_dirty = True  # bisa jadi goal yang tidak tercatat di sini -> cek ke Claude Code setelah giliran
                return
        g.checks += 1
        self.turn_checks += 1
        g.last_reason = reason or ""
        g.paused, g.pause_cause = False, ""
        self.goal_line(T(f"🎯 Goal check #{g.checks} · not met yet · {clip(oneline(reason or '(no reason given)'), 200)}",
                         f"🎯 Cek goal #{g.checks} · belum terpenuhi · {clip(oneline(reason or '(tanpa alasan)'), 200)}"), "cyan")

    def on_notification(self, data: dict[str, Any]) -> None:
        """Pemberitahuan dari Claude Code (mis. batas Stop hook / goal)."""
        text = str(data.get("text") or data.get("content") or "").strip()
        if data.get("key") == "stop-hook-block-cap":
            m = re.search(r"(\d+) consecutive", text)
            n = T(f"{m.group(1)} times in a row" if m else "repeatedly", f"{m.group(1)}x" if m else "berkali-kali")
            g = self.goal
            self.turn_capped = True
            if g:
                g.paused, g.pause_cause = True, "cap"
                self.goal_note = ""
                self.goal_line(T(f"⏸ Goal paused: Claude was judged short of the goal {n} without using any tool. "
                                 "Usually the condition can't be proven from the conversation, or it needs input from you. "
                                 "Send a message to continue, /goal clear to cancel "
                                 "(limit: CLAUDE_CODE_STOP_HOOK_BLOCK_CAP).",
                                 f"⏸ Goal dijeda: {n} berturut-turut Claude dinilai belum memenuhi goal tanpa memakai tool. "
                                 "Biasanya kondisinya tidak bisa dibuktikan dari percakapan atau butuh input darimu. "
                                 "Kirim pesan untuk melanjutkan, /goal clear untuk membatalkan "
                                 "(batas: CLAUDE_CODE_STOP_HOOK_BLOCK_CAP)."), "yellow")
            else:
                self.goal_line(f"⚠ {text}", "yellow")
            return
        if text:
            self.goal_line(text, "yellow" if data.get("color") == "warning" else "dim")

    async def refresh_context(self, client: ClaudeSDKClient, warn: bool = True) -> None:
        try:
            usage = await asyncio.wait_for(client.get_context_usage(), 5)
            self.ctx_pct = float(usage.get("percentage", 0))
        except Exception:
            return
        if warn and self.ctx_pct >= 80:
            await self.say(T(f"[yellow]⚠ Context is {self.ctx_pct:.0f}% full. Type /compact to summarize it.[/]",
                             f"[yellow]⚠ Konteks sudah {self.ctx_pct:.0f}% terpakai. Ketik /compact untuk meringkas.[/]"))



# ---------- perintah tambahan: /budget, /notify ----------
@command("/budget")
async def cmd_budget(client: Any, ui: UI, arg: str) -> Any:
    budget_command(ui, arg)


@command("/notify")
async def cmd_notify(client: Any, ui: UI, arg: str) -> Any:
    await asyncio.to_thread(notify_command, ui, arg)

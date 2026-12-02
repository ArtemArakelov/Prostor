"""Сервисный слой: всё, что вызывает веб-сервер. Клиент никогда не присылает пути — только id предложений."""
import json
import threading

from . import actions, agents, config as C, llm, sandbox, scanner

_LOCK = threading.Lock()
_PROPOSALS = {}   # pc -> {id: proposal}


def fleet_meta():
    sandbox.ensure()
    return json.loads(C.FLEET_FILE.read_text(encoding="utf-8"))


def _meta(pc):
    m = fleet_meta()
    if pc not in m:
        raise ValueError("неизвестный компьютер")
    return m[pc]


def pc_stats(pc):
    meta = _meta(pc)
    root = C.PCS_DIR / pc
    files_gb = sum(f["size_gb"] for f in scanner.scan(root))
    used = meta["system_gb"] + files_gb
    free = meta["total_gb"] - used
    stubs = scanner.scan_stubs(root)
    pct = free / meta["total_gb"] * 100
    days = free / meta["growth_gb_day"] if meta["growth_gb_day"] > 0 else None
    if pct < 8 or (days is not None and days < 14):
        status = "red"
    elif pct < 15 or (days is not None and days < 45):
        status = "yellow"
    else:
        status = "green"
    return {"pc": pc, "user": meta["user"], "role": meta["role"], "total_gb": meta["total_gb"],
            "used_gb": round(used, 1), "free_gb": round(free, 1), "free_pct": round(pct, 1),
            "days_to_full": None if days is None else int(days), "status": status,
            "archived_gb": round(sum(float(s.get("size_gb", 0)) for s in stubs), 1),
            "archived_count": len(stubs)}


def totals():
    rows = actions.read_log_all()
    ok = [r for r in rows if r["status"] == "ok"]
    deleted = sum(r["size_gb"] for r in ok if r["action"] == "delete")
    archived = sum(r["size_gb"] for r in ok if r["action"] == "archive")
    restored = sum(r["size_gb"] for r in ok if r["action"] == "restore")
    return {"freed_gb": round(deleted + archived - restored, 1), "deleted_gb": round(deleted, 1),
            "archived_gb": round(archived - restored, 1),
            "declined": sum(1 for r in rows if r["action"] == "declined"),
            "blocked": sum(1 for r in rows if r["status"] == "blocked")}


def fleet_overview():
    pcs = [pc_stats(pc) for pc in fleet_meta()]
    return {"pcs": pcs, "totals": totals(),
            "ai": {"enabled": llm.enabled(), "model": llm.describe()},
            "scale_note": "Демо-масштаб: 1 КБ реального файла = 1 ГБ на «диске»"}


def scan_pc(pc, use_ai=True):
    meta = _meta(pc)
    root = C.PCS_DIR / pc
    files = scanner.scan(root)
    result = agents.classify(root, files, use_ai=use_ai)
    props = result["proposals"]
    with _LOCK:
        _PROPOSALS[pc] = {p["id"]: p for p in props}
    stats = pc_stats(pc)
    sums = {g: round(sum(p["size_gb"] for p in props if p["group"] == g), 1) for g in agents.GROUP_ORDER}
    message, message_ai = agents.compose_message(meta, stats, props, use_ai=use_ai)
    return {"pc": pc, "user": meta["user"], "stats": stats, "proposals": props, "potential_gb": sums,
            "message": message, "message_ai": message_ai,
            "ai_count": sum(1 for p in props if p.get("source") == "ai"),
            **{k: result[k] for k in ("hidden_count", "keep_count", "ai_used", "ai_note")}}


def apply_decisions(pc, approved_ids, partial=False):
    """partial=True: выполнить только указанные (кнопка в строке), остальные предложения остаются."""
    meta = _meta(pc)
    root = C.PCS_DIR / pc
    with _LOCK:
        props = _PROPOSALS.get(pc) if partial else _PROPOSALS.pop(pc, None)
    if props is None:
        raise ValueError("Сначала выполните сканирование")
    before = pc_stats(pc)["free_gb"]
    approved = set(approved_ids)
    results = []
    for pid in approved:
        if pid not in props:
            results.append({"status": "blocked", "path": "?", "note": "неизвестное предложение — игнорирую"})
            continue
        results.append(actions.execute(pc, meta["user"], root, props[pid]))
    if partial:
        with _LOCK:
            for pid in approved:
                _PROPOSALS.get(pc, {}).pop(pid, None)
    for pid, p in ({} if partial else props).items():
        if pid not in approved:
            actions.log({"pc": pc, "user": meta["user"], "action": "declined", "path": p["path"],
                         "size_gb": p["size_gb"], "category": p["category"], "status": "declined",
                         "note": "сотрудник отклонил"})
    after = pc_stats(pc)
    return {"results": results, "freed_gb": round(after["free_gb"] - before, 1), "stats": after,
            "blocked": [r for r in results if r["status"] != "ok"]}


def archived_list(pc=None):
    out = []
    for name in ([pc] if pc else list(fleet_meta())):
        meta = _meta(name)
        for s in scanner.scan_stubs(C.PCS_DIR / name):
            out.append({"pc": name, "user": meta["user"], "stub": s["stub"], "original": s.get("original"),
                        "size_gb": s.get("size_gb"), "archived_at": s.get("archived_at")})
    return out


def restore_item(pc, stub_rel):
    meta = _meta(pc)
    res = actions.restore(pc, meta["user"], C.PCS_DIR / pc, stub_rel, pc_stats(pc)["free_gb"])
    return {"result": res, "stats": pc_stats(pc)}


def reset_demo():
    with _LOCK:
        _PROPOSALS.clear()
    sandbox.generate()

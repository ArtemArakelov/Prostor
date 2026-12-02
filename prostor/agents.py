"""Агенты: Классификатор и Переговорщик. Правила решают очевидное, ИИ — неочевидное.
Важное ограничение безопасности: ИИ может только предложить АРХИВ (обратимо) или пропустить файл —
запросить удаление он не может."""
import json

from . import config as C
from . import llm, rules, scanner

GROUP_ORDER = {"safe": 0, "duplicate": 1, "ask": 2}

CLASSIFIER_SYSTEM = (
    "Ты — классификатор файлов для утилиты очистки диска на рабочем компьютере. "
    "Тебе дают ТОЛЬКО метаданные (путь, размер, возраст), содержимого ты не видишь. "
    "Для каждого файла реши: предложить сотруднику убрать его в архив ('propose') или оставить ('skip'). "
    "Если по пути видно, что это активный проект, рабочий документ или недавний файл — 'skip'. "
    "Если сомневаешься — 'skip'. Объясни решение ОДНОЙ короткой фразой по-русски простыми словами "
    "для сотрудника без технической подготовки (до 90 символов). "
    "confidence от 0 до 1 — насколько ты уверен, что файл можно безопасно убрать в архив. "
    "Отвечай ТОЛЬКО JSON-массивом без пояснений и без markdown: "
    '[{"i":0,"decision":"propose","confidence":0.8,"reason":"..."}]'
)


def _proposal(f, r):
    return {"id": f["id"], "path": f["path"], "size_gb": round(f["size_gb"], 2),
            "age_days": f["age_days"], "ext": f["ext"], **r}


def _keep_score(f):
    dirs = [d.lower() for d in f["path"].split("/")[:-1]]
    pref = (0 if "downloads" in dirs else 2) + (0 if "desktop" in dirs else 1)
    return ((100 if f["protected"] else 0) + pref, f["mtime"])


def _find_duplicates(root, files):
    by_size = {}
    for f in files:
        if f["size"] > 0 and not (f["rule"] and f["rule"]["group"] == "safe"):
            by_size.setdefault(f["size"], []).append(f)
    groups = []
    for fs in by_size.values():
        if len(fs) < 2:
            continue
        by_hash = {}
        for f in fs:
            by_hash.setdefault(scanner.file_hash(root / f["path"]), []).append(f)
        groups += [g for g in by_hash.values() if len(g) > 1]
    return groups


def _offline_ambiguous(f):
    return (0.5 if f["age_days"] >= 90 else 0.3), "Большой файл, назначение неясно — без ИИ не предлагаю"


def _refine_with_ai(items):
    """items: список файлов с полем _rule_cat. Возвращает {i: {...}} и заметку."""
    payload = [{"i": i, "path": f["path"], "size_gb": round(f["size_gb"], 2), "age_days": f["age_days"],
                "ext": f["ext"], "rule_category": f.get("_cat")} for i, f in enumerate(items)]
    text = llm.ask(CLASSIFIER_SYSTEM, json.dumps(payload, ensure_ascii=False), max_tokens=3000)
    out = {}
    for row in llm.parse_json_array(text):
        try:
            i = int(row["i"])
            out[i] = {"decision": row["decision"], "confidence": float(row.get("confidence", 0)),
                      "reason": str(row.get("reason", "")).strip()[:140]}
        except (KeyError, ValueError, TypeError):
            continue
    return out


def classify(root, files, use_ai=True):
    """Возвращает dict: proposals, keep_count, hidden_count, ai_used, ai_note."""
    for f in files:
        f["protected"] = rules.is_protected(f["path"])
        f["rule"] = rules.classify(f)
    proposals, used_ids = [], set()

    for g in _find_duplicates(root, files):
        keep = max(g, key=_keep_score)
        kdir = "/".join(keep["path"].split("/")[-2:])
        for f in g:
            if f is keep or f["protected"] or f["age_days"] < C.RECENT_DAYS:
                continue
            proposals.append(_proposal(f, {
                "group": "duplicate", "category": "duplicate", "action": "delete", "confidence": 0.99,
                "source": "rules", "reason": f"Точная копия файла …/{kdir} — оригинал останется"}))
            used_ids.add(f["id"])

    ai_items = []
    for f in files:
        if f["id"] in used_ids:
            continue
        r = f["rule"]
        if r and r["group"] == "safe":
            proposals.append(_proposal(f, r))
        elif r and r["group"] == "ask":
            f["_cat"] = r["category"]
            ai_items.append(f)
        elif (r is None and not f["protected"] and f["age_days"] >= C.RECENT_DAYS
              and f["size_gb"] >= C.AMBIGUOUS_GB):
            f["_cat"] = None
            ai_items.append(f)

    ai_used, ai_note, refined = False, "", {}
    if ai_items and use_ai:
        if not llm.enabled():
            ai_note = "ИИ не подключён (нет ключа API) — работаю по правилам"
        else:
            try:
                refined = _refine_with_ai(ai_items)
                ai_used = True
            except Exception as e:
                ai_note = f"ИИ недоступен ({e}) — работаю по правилам"
                print("[Простор] ИИ недоступен:", e, flush=True)
    elif ai_items:
        ai_note = "ИИ выключен — работаю по правилам"

    for i, f in enumerate(ai_items):
        r, ai = f["rule"], refined.get(i)
        if r:  # правило уже предложило; ИИ может только снять предложение или уточнить текст
            if ai and ai["decision"] == "skip":
                continue
            r = dict(r)
            if ai and ai["decision"] == "propose":
                r["reason"] = ai["reason"] or r["reason"]
                r["confidence"] = round((r["confidence"] + max(0.0, min(1.0, ai["confidence"]))) / 2, 2)
                r["source"] = "ai"
            proposals.append(_proposal(f, r))
        else:  # файл неочевиден: ИИ может предложить только архив
            if ai and ai["decision"] == "propose":
                proposals.append(_proposal(f, {
                    "group": "ask", "category": "ai_found", "action": "archive",
                    "confidence": round(max(0.0, min(1.0, ai["confidence"])), 2), "source": "ai",
                    "reason": ai["reason"] or "ИИ считает, что файл давно не нужен"}))
            elif not ai:
                conf, reason = _offline_ambiguous(f)
                proposals.append(_proposal(f, {
                    "group": "ask", "category": "ai_found", "action": "archive",
                    "confidence": conf, "source": "rules", "reason": reason}))

    shown = [p for p in proposals if p["confidence"] >= C.CONF_MIN]
    shown.sort(key=lambda p: (GROUP_ORDER[p["group"]], -p["size_gb"]))
    return {"proposals": shown, "hidden_count": len(proposals) - len(shown),
            "keep_count": len(files) - len(shown), "ai_used": ai_used, "ai_note": ai_note}


def compose_message(meta, stats, proposals, use_ai=True):
    """Переговорщик: сообщение сотруднику."""
    sums = {g: sum(p["size_gb"] for p in proposals if p["group"] == g) for g in GROUP_ORDER}
    total = sum(sums.values())
    facts = (f"{meta['user']}, на компьютере свободно {stats['free_gb']:.0f} из {stats['total_gb']:.0f} ГБ. "
             f"Можно освободить около {total:.0f} ГБ.")
    parts = []
    if sums["safe"] >= 0.1:
        parts.append(f"{sums['safe']:.0f} ГБ временных данных и старых установщиков")
    if sums["duplicate"] >= 0.1:
        parts.append(f"{sums['duplicate']:.1f} ГБ точных копий")
    if sums["ask"] >= 0.1:
        parts.append(f"{sums['ask']:.0f} ГБ крупных файлов, которые давно не менялись")
    joined = ", ".join(parts[:-1]) + (" и " if len(parts) > 1 else "") + parts[-1] if parts else ""
    detail = f" Это {joined}." if parts else ""
    fallback = (f"{facts}{detail} Ничего не тронется без вашего «да», а файлы, убранные в архив, "
                f"можно вернуть в один клик.")
    if not (use_ai and llm.enabled()):
        return fallback, False
    try:
        text = llm.ask(
            "Ты пишешь короткие вежливые сообщения сотрудникам от имени ИТ-помощника. Без технического "
            "жаргона, без markdown, без эмодзи.",
            f"Напиши сообщение сотруднику (2–3 предложения). Имя: {meta['user']}. Свободно {stats['free_gb']:.0f} "
            f"из {stats['total_gb']:.0f} ГБ. Можно освободить около {total:.0f} ГБ:{detail.replace(' Это', '', 1).rstrip('.')}. Обязательно скажи, что ничего не "
            f"будет сделано без согласия сотрудника и что файлы из архива можно вернуть. Используй числа как есть.",
            max_tokens=300)
        text = text.strip()
        return (text, True) if 40 < len(text) < 700 and "```" not in text else (fallback, False)
    except Exception as e:
        print("[Простор] ИИ не написал сообщение:", e, flush=True)
        return fallback, False

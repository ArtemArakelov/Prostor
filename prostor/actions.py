"""Исполнитель: удаление мусора, перенос в архив с заглушкой, возврат. Всё пишется в журнал."""
import json
import os
import shutil
import time
from pathlib import Path

from . import config as C
from . import guard


def _now_iso():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log(entry):
    C.DATA.mkdir(parents=True, exist_ok=True)
    entry = {"ts": _now_iso(), **entry}
    with open(C.LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def read_log(limit=60):
    if not C.LOG_FILE.exists():
        return []
    rows = []
    for line in C.LOG_FILE.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows[-limit:][::-1]


def read_log_all():
    return read_log(10 ** 9)[::-1]


def _unique(dest: Path):
    if not dest.exists():
        return dest
    n = 1
    while True:
        cand = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        if not cand.exists():
            return cand
        n += 1


def execute(pc, user, root: Path, proposal):
    """Выполняет одно одобренное предложение. Возвращает dict-результат."""
    rel, action = proposal["path"], proposal["action"]
    base = {"pc": pc, "user": user, "action": action, "path": rel,
            "size_gb": proposal["size_gb"], "category": proposal["category"]}
    ok, why = guard.check(root, rel, action)
    if not ok:
        res = {**base, "status": "blocked", "note": why}
        log(res)
        return res
    src = root / rel
    try:
        if action == "delete":
            os.remove(src)
            note = "удалено"
        else:
            dest = _unique(C.ARCHIVE_DIR / pc / rel)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            stub = src.with_name(src.name + C.STUB_SUFFIX)
            stub.write_text(json.dumps({
                "original": rel, "archived_to": dest.relative_to(C.ARCHIVE_DIR).as_posix(),
                "size_gb": proposal["size_gb"], "archived_at": _now_iso(),
                "note": "Файл перенесён в архив Простора. Нажмите «Вернуть» в панели."},
                ensure_ascii=False, indent=2), encoding="utf-8")
            note = "перенесено в архив, на месте остался ярлык"
        res = {**base, "status": "ok", "note": note}
    except OSError as e:
        res = {**base, "status": "error", "note": f"ошибка: {e}"}
    log(res)
    return res


def restore(pc, user, root: Path, stub_rel, free_gb):
    base = {"pc": pc, "user": user, "action": "restore", "path": stub_rel, "category": "restore"}
    stub = root / stub_rel
    try:
        if not stub_rel.endswith(C.STUB_SUFFIX) or root.resolve() not in stub.resolve().parents:
            raise ValueError("недопустимый ярлык")
        data = json.loads(stub.read_text(encoding="utf-8"))
        orig = (root / data["original"])
        arch = (C.ARCHIVE_DIR / data["archived_to"])
        arch_root = (C.ARCHIVE_DIR / pc).resolve()
        if root.resolve() not in orig.resolve().parents or arch_root not in arch.resolve().parents:
            raise ValueError("ярлык указывает за пределы разрешённых папок")
        size_gb = float(data.get("size_gb", 0))
        if not arch.is_file():
            raise ValueError("файл в архиве не найден")
        if orig.exists():
            raise ValueError("на прежнем месте уже есть файл")
        if size_gb > free_gb:
            raise ValueError(f"не хватает места ({free_gb:.1f} ГБ свободно, нужно {size_gb:.1f}) — сначала освободите место")
    except (ValueError, KeyError, OSError) as e:
        res = {**base, "size_gb": 0, "status": "blocked", "note": str(e)}
        log(res)
        return res
    orig.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(arch), str(orig))
    stub.unlink()
    res = {**base, "path": data["original"], "size_gb": size_gb, "status": "ok", "note": "файл возвращён на место"}
    log(res)
    return res

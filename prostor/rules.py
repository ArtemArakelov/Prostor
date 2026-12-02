"""Правила: что очевидно мусор, что защищено, что стоит спросить у человека."""
import re

from . import config as C

PROTECTED_DIRS = {"windows", "program files", "program files (x86)", "programdata",
                  ".git", ".ssh", "договоры_подписанные"}
PROTECTED_EXT = {".kdbx", ".pem", ".key", ".pfx", ".ppk"}
JUNK_DIRS = {"temp", "tmp", "$recycle.bin", "__pycache__"}
REGEN_DIRS = {"node_modules", "build", "dist", "target", ".venv", "venv"}
INSTALLER_EXT = {".exe", ".msi", ".dmg", ".pkg"}
VERSION_RE = re.compile(r"(копия|copy|\(\d+\)|_v\d+|финал_?\d+|final_?\d+|правки|последн)", re.I)


def _parts(rel):
    ps = [x.lower() for x in rel.replace("\\", "/").split("/")]
    return ps[:-1], ps[-1]


def is_protected(rel):
    dirs, name = _parts(rel)
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    return (any(d in PROTECTED_DIRS for d in dirs) or ext in PROTECTED_EXT
            or name.startswith(".env"))


def _r(group, category, action, reason, conf):
    return {"group": group, "category": category, "action": action,
            "reason": reason, "confidence": conf, "source": "rules"}


def classify(f):
    """Правило для файла или None, если по правилам неочевидно."""
    rel, age, gb, ext = f["path"], f["age_days"], f["size_gb"], f["ext"]
    if is_protected(rel) or age < C.RECENT_DAYS:
        return None
    dirs, name = _parts(rel)
    months = max(1, age // 30)
    if any(d in JUNK_DIRS or "cache" in d for d in dirs) or ext == ".tmp":
        return _r("safe", "junk", "delete",
                  "Временные данные программ — создаются заново автоматически", 0.98)
    if ext in INSTALLER_EXT and "downloads" in dirs and age >= C.INSTALLER_DAYS:
        return _r("safe", "installer", "delete",
                  f"Старый установщик ({months} мес. в Загрузках) — при нужде скачивается заново", 0.95)
    if any(d in REGEN_DIRS for d in dirs) and age >= C.REGEN_DAYS:
        return _r("ask", "regenerable", "delete",
                  "Восстанавливается одной командой (установка зависимостей или сборка)", 0.9)
    if VERSION_RE.search(name) and age >= C.VERSION_DAYS:
        return _r("ask", "version_copy", "archive",
                  f"Похоже на старую версию или копию, не менялась {months} мес.", 0.7)
    if gb >= C.BIG_GB and age >= C.OLD_DAYS:
        return _r("ask", "big_old", "archive",
                  f"Большой файл, не менялся {months} мес.", 0.85)
    return None

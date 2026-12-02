"""Контролёр безопасности — обычный код, не ИИ. Может запретить любое действие."""
import time
from pathlib import Path

from . import config as C
from . import rules


def check(pc_root: Path, rel: str, action: str, now=None):
    if action not in ("delete", "archive"):
        return False, "неизвестное действие"
    parts = rel.replace("\\", "/").split("/")
    if "\x00" in rel or rel.startswith(("/", "\\")) or ".." in parts:
        return False, "недопустимый путь"
    p = pc_root / rel
    if p.is_symlink():
        return False, "символическая ссылка — пропускаю"
    try:
        real, root_real = p.resolve(), pc_root.resolve()
    except OSError:
        return False, "путь не читается"
    if root_real not in real.parents:
        return False, "путь вне папки компьютера"
    if not p.is_file():
        return False, "файл не найден"
    if rules.is_protected(rel):
        return False, "защищённый путь (система, программы, .git, пароли)"
    age_days = ((now or time.time()) - p.stat().st_mtime) / 86400
    if age_days < C.RECENT_DAYS:
        return False, "файл менялся недавно — возможно, используется"
    try:
        open(p, "r+b").close()
    except OSError:
        return False, "файл занят другой программой"
    return True, ""

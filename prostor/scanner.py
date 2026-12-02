"""Сканер: собирает метаданные файлов. Содержимое читается только локально для поиска точных копий."""
import hashlib
import json
import os
import stat
import time
from pathlib import Path

from . import config as C


def file_id(rel):
    return hashlib.sha1(rel.encode("utf-8")).hexdigest()[:10]


def scan(root: Path, now=None):
    now = now or time.time()
    out = []
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            if name.endswith(C.STUB_SUFFIX):
                continue
            p = Path(dirpath) / name
            try:
                st = p.lstat()
            except OSError:
                continue
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
                continue
            rel = p.relative_to(root).as_posix()
            out.append({
                "id": file_id(rel), "path": rel, "size": st.st_size,
                "size_gb": C.gb_of(st.st_size), "mtime": st.st_mtime,
                "age_days": int((now - st.st_mtime) // 86400),
                "ext": p.suffix.lower(),
            })
    return out


def scan_stubs(root: Path):
    out = []
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            if not name.endswith(C.STUB_SUFFIX):
                continue
            p = Path(dirpath) / name
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            data["stub"] = p.relative_to(root).as_posix()
            out.append(data)
    return out


def file_hash(path: Path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

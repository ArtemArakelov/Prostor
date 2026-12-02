import os
from pathlib import Path

BASE = Path(os.environ.get("PROSTOR_HOME") or Path(__file__).resolve().parent.parent)
DATA = BASE / "data"
SANDBOX = BASE / "sandbox"
PCS_DIR = SANDBOX / "pcs"
ARCHIVE_DIR = SANDBOX / "archive"      # в продукте это NAS / облако компании
FLEET_FILE = DATA / "fleet.json"
LOG_FILE = DATA / "log.jsonl"
STUB_SUFFIX = ".prostor.json"          # ярлык-заглушка на месте архивированного файла

# Демо-масштаб: 1 КБ реального файла = 1 ГБ «как будто на диске»
def gb_of(real_bytes):
    return real_bytes / 1024.0

def bytes_for(gb):
    return max(1, int(round(gb * 1024)))

RECENT_DAYS = 3        # файлы, менявшиеся недавно, не трогаем
OLD_DAYS = 180         # «давно не менялся» для больших файлов
BIG_GB = 1.0
AMBIGUOUS_GB = 0.5     # от этого размера неочевидные файлы отдаём на оценку ИИ
INSTALLER_DAYS = 60
VERSION_DAYS = 90
REGEN_DAYS = 90
CONF_MIN = 0.6         # ниже этой уверенности предложение не показывается сотруднику



# Ключи API можно положить в файл .env рядом с run.py (строки вида GEMINI_API_KEY=ваш_ключ)
def _load_env(path=BASE / ".env"):
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and not os.environ.get(k):
            os.environ[k] = v


_load_env()

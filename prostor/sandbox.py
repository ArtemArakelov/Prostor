"""Генератор демо-парка: 5 выдуманных компьютеров (масштаб: 1 КБ файла = 1 ГБ)."""
import hashlib
import json
import os
import shutil
import time

from . import config as C


def _profiles():
    # (путь, ГБ, возраст в днях[, seed содержимого — одинаковый seed = точная копия])
    anna = "Users/anna"
    buh = [
        (f"{anna}/Downloads/Setup_1C_old.exe", 2.1, 300),
        (f"{anna}/Downloads/Setup_Office_2019.msi", 1.4, 420),
        (f"{anna}/Downloads/chrome_installer_old.exe", 0.1, 380),
        (f"{anna}/Downloads/Договор_Иванов.pdf", 0.1, 40, "dog_ivanov"),
        (f"{anna}/Downloads/Договор_Иванов (1).pdf", 0.1, 40, "dog_ivanov"),
        (f"{anna}/Desktop/Договор_Иванов (2).pdf", 0.1, 40, "dog_ivanov"),
        (f"{anna}/Documents/Договоры/Договор_Иванов.pdf", 0.1, 40, "dog_ivanov"),
        (f"{anna}/Documents/Договоры_подписанные/Договор_Петров.pdf", 0.1, 200),
        (f"{anna}/Documents/Договоры_подписанные/Договор_Сидоров.pdf", 0.1, 150),
        (f"{anna}/Documents/Отчёты/Отчёт_2023_финал.xlsx", 0.3, 300),
        (f"{anna}/Documents/Отчёты/Отчёт_2023_финал_2.xlsx", 0.3, 290),
        (f"{anna}/Documents/Отчёты/Баланс_2024.xlsx", 0.4, 20),
        (f"{anna}/Documents/Архив/Выписки_банк_2021.zip", 3.2, 900),
        (f"{anna}/Documents/Архив/Сканы_2020.zip", 6.5, 1100),
        (f"{anna}/AppData/Local/Google/Chrome/Cache/data_0", 3.0, 6),
        (f"{anna}/AppData/Local/Google/Chrome/Cache/data_1", 2.0, 20),
        (f"{anna}/AppData/Local/Temp/tmp_a81f.tmp", 1.2, 9),
        (f"{anna}/AppData/Local/Temp/install.log", 0.4, 40),
        ("$Recycle.Bin/old_report.xlsx", 0.8, 120),
        ("Windows/Logs/CBS.log", 5.0, 2),
        ("Program Files/1C/data.bin", 22.0, 30),
    ]
    v = "Users/vlad"
    video = [
        (f"{v}/Videos/RAW/raw_2024_wedding.mov", 18.4, 410),
        (f"{v}/Videos/RAW/raw_2025_interview.mov", 32.0, 250),
        (f"{v}/Videos/RAW/b-roll_city.mov", 40.0, 300),
        (f"{v}/Videos/Renders/old_render_4k.mov", 34.0, 600),
        (f"{v}/Videos/Exports/promo_final.mp4", 4.1, 200),
        (f"{v}/Videos/Exports/promo_final_v2.mp4", 4.3, 190),
        (f"{v}/Videos/Exports/promo_final_v3.mp4", 4.5, 20),
        (f"{v}/Videos/Projects/Promo.prproj", 0.2, 5),
        (f"{v}/Videos/Archive/old_project_2022.zip", 24.0, 1000),
        (f"{v}/AppData/Local/Adobe/MediaCache/peak_cache.db", 26.0, 8),
        (f"{v}/AppData/Local/Adobe/MediaCache/conformed.cfa", 3.0, 12),
        (f"{v}/AppData/Local/Temp/render_tmp.tmp", 6.5, 15),
        (f"{v}/Downloads/Premiere_Setup_old.exe", 2.8, 500),
        (f"{v}/Downloads/stock_footage_pack.zip", 11.0, 120),
        (f"{v}/Downloads/lut_pack.zip", 0.8, 100),
        ("Windows/Logs/CBS.log", 9.0, 2),
        ("Program Files/Adobe/Premiere/bin.dat", 60.0, 100),
    ]
    i = "Users/igor"
    dev = [
        (f"{i}/Projects/old-shop/node_modules/.pkg_blob", 6.0, 400),
        (f"{i}/Projects/old-shop/build/out.bin", 2.2, 400),
        (f"{i}/Projects/old-shop/src/app.js", 0.01, 400),
        (f"{i}/Projects/active-app/src/main.py", 0.01, 1),
        (f"{i}/Projects/active-app/.git/objects/pack/pack-1.pack", 1.8, 5),
        (f"{i}/Projects/ml-experiments/checkpoints/model_v1.ckpt", 8.0, 420),
        (f"{i}/Projects/ml-experiments/checkpoints/model_v2.ckpt", 8.0, 300),
        (f"{i}/Projects/ml-experiments/checkpoints/model_v3.ckpt", 8.0, 220),
        (f"{i}/Projects/ml-experiments/checkpoints/model_final.ckpt", 8.0, 10),
        (f"{i}/.cache/pip/wheels.bin", 4.4, 30),
        (f"{i}/.cache/huggingface/blob.bin", 12.0, 60),
        (f"{i}/AppData/Local/Temp/build_tmp.tmp", 2.0, 10),
        (f"{i}/Downloads/ubuntu-22.04.iso", 4.7, 500),
        (f"{i}/Downloads/win10.iso", 5.4, 700),
        (f"{i}/Downloads/docker_desktop_old.exe", 0.6, 300),
        ("Windows/Logs/CBS.log", 4.0, 2),
        ("Program Files/Docker/vm.img", 30.0, 20),
    ]
    m = "Users/maria"
    sekr = [
        (f"{m}/Downloads/Приказ_№12.pdf", 0.2, 100, "prikaz12"),
        (f"{m}/Desktop/Приказ_№12.pdf", 0.2, 100, "prikaz12"),
        (f"{m}/Documents/Приказы/Приказ_№12.pdf", 0.2, 100, "prikaz12"),
        (f"{m}/Documents/Сканы/scan_2022_01.pdf", 0.2, 800),
        (f"{m}/Documents/Сканы/scan_2022_02.pdf", 0.2, 800),
        (f"{m}/Documents/Сканы/scan_2022_03.pdf", 0.2, 800),
        (f"{m}/Documents/Сканы/scan_2022_04.pdf", 0.2, 800),
        (f"{m}/Desktop/Презентация_финал.pptx", 0.5, 200),
        (f"{m}/Desktop/Презентация_финал_2.pptx", 0.5, 190),
        (f"{m}/Desktop/Презентация_финал_правки_последняя.pptx", 0.5, 180),
        (f"{m}/Downloads/Zoom_old.exe", 0.2, 300),
        (f"{m}/Downloads/Teams_old.msi", 0.3, 250),
        (f"{m}/Documents/Фото/Корпоратив_2019.zip", 7.5, 1600),
        (f"{m}/Documents/Видео/Конференция_2021.mp4", 5.2, 900),
        (f"{m}/AppData/Local/Temp/tmp_scan.tmp", 2.0, 12),
        (f"{m}/AppData/Local/Microsoft/Edge/Cache/f_0001", 3.5, 9),
        (f"{m}/Documents/Личное/Пароли.kdbx", 0.01, 20),
        ("$Recycle.Bin/черновик.docx", 1.6, 80),
        ("Windows/Logs/CBS.log", 5.0, 2),
        ("Program Files/Office/bin.dat", 15.0, 50),
    ]
    k = "Users/katya"
    design = [
        (f"{k}/Design/Постер/Постер_финал.psd", 2.4, 400),
        (f"{k}/Design/Постер/Постер_финал_2.psd", 2.5, 350),
        (f"{k}/Design/Постер/Постер_финал_правки.psd", 2.6, 300),
        (f"{k}/Design/Постер/Постер_NEW.psd", 2.7, 15),
        (f"{k}/Design/Брендбук/logo_v1.psd", 1.2, 500),
        (f"{k}/Design/Брендбук/logo_v2.psd", 1.3, 450),
        (f"{k}/Design/Брендбук/logo_v3.psd", 1.4, 20),
        (f"{k}/Design/Стоки/stock_photos_2022.zip", 15.0, 900),
        (f"{k}/Design/Рендеры/render_4k_01.png", 4.5, 250),
        (f"{k}/Design/Рендеры/render_4k_02.png", 4.5, 250),
        (f"{k}/Design/Шрифты/Fonts_pack.zip", 3.0, 700),
        (f"{k}/Downloads/Illustrator_Setup_old.exe", 2.2, 600),
        (f"{k}/AppData/Local/Adobe/Photoshop/Cache/scratch.tmp", 18.0, 10),
        (f"{k}/AppData/Local/Temp/photoshop_tmp.tmp", 9.0, 14),
        ("$Recycle.Bin/old_banner.psd", 3.1, 90),
        ("Windows/Logs/CBS.log", 6.0, 2),
        ("Program Files/Adobe/Photoshop/bin.dat", 45.0, 60),
    ]
    return [
        dict(pc="buh-02", user="Анна", role="Бухгалтер", total_gb=128, free_gb=14, growth=0.35, files=buh),
        dict(pc="video-01", user="Влад", role="Видеомонтажёр", total_gb=512, free_gb=18, growth=1.8, files=video),
        dict(pc="dev-03", user="Игорь", role="Программист", total_gb=256, free_gb=11, growth=0.9, files=dev),
        dict(pc="sekr-04", user="Мария", role="Секретарь", total_gb=128, free_gb=6, growth=0.25, files=sekr),
        dict(pc="design-05", user="Катя", role="Дизайнер", total_gb=256, free_gb=22, growth=1.2, files=design),
    ]


def _content(seed, n):
    block = hashlib.sha256(seed.encode("utf-8")).digest()
    return (block * (n // len(block) + 1))[:n]


def _wipe():
    if C.SANDBOX.exists():
        if C.SANDBOX.resolve().parent != C.BASE.resolve():
            raise RuntimeError("Неожиданный путь песочницы — не удаляю")
        shutil.rmtree(C.SANDBOX)
    if C.LOG_FILE.exists():
        C.LOG_FILE.unlink()


def generate(now=None):
    now = now or time.time()
    _wipe()
    fleet = {}
    for p in _profiles():
        root = C.PCS_DIR / p["pc"]
        files_gb = 0.0
        for item in p["files"]:
            rel, gb, age = item[0], item[1], item[2]
            seed = item[3] if len(item) > 3 else rel
            fp = root / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            data = _content(seed, C.bytes_for(gb))
            fp.write_bytes(data)
            t = now - age * 86400
            os.utime(fp, (t, t))
            files_gb += C.gb_of(len(data))
        system_gb = p["total_gb"] - files_gb - p["free_gb"]
        if system_gb < 10:
            raise RuntimeError(f"Профиль {p['pc']}: слишком мало места на «системе»")
        fleet[p["pc"]] = dict(user=p["user"], role=p["role"], total_gb=p["total_gb"],
                              system_gb=round(system_gb, 2), growth_gb_day=p["growth"])
    C.DATA.mkdir(parents=True, exist_ok=True)
    C.FLEET_FILE.write_text(json.dumps(fleet, ensure_ascii=False, indent=2), encoding="utf-8")
    C.ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    return fleet


def ensure():
    if not C.FLEET_FILE.exists() or not C.PCS_DIR.exists():
        generate()

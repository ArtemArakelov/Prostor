"""Запуск: python run.py  (опции: --port 8765, --no-browser, --reset)"""
import argparse
import threading
import webbrowser

from prostor import config as C, llm, sandbox, server, service

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8765)
ap.add_argument("--no-browser", action="store_true")
ap.add_argument("--reset", action="store_true", help="пересоздать демо-парк")
a = ap.parse_args()

if a.reset:
    sandbox.generate()
else:
    sandbox.ensure()
service.fleet_meta()
srv = server.make_server(a.port)
url = f"http://127.0.0.1:{a.port}/"
print("Простор запущен:", url)
print("Режим ИИ:", f"включён ({llm.describe()})" if llm.enabled() else "выключен (нет ключа API) — работаю по правилам")
print("Остановить: Ctrl+C")
if not a.no_browser:
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
try:
    srv.serve_forever()
except KeyboardInterrupt:
    print("\nОстановлено")

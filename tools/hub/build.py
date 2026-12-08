#!/usr/bin/env python3
"""Збирання сторінки «Judex» (колишня робоча назва — «Case-law: all in one») (index.html у корені репозиторію) з вихідних файлів цієї теки.

Автор: В'ячеслав Плескач. Версія 1.0 (07.12.2026).

Сторінку змінюють лише тут: engine.js (механізм вкладок), tabs.js (опис вкладок), style.css (стилі, теми),
shell.html (каркас: шапка, підвал, лічильник). Готовий index.html вручну не правити — наступне збирання його перезапише.
  python3 -I tools/hub/build.py            — зібрати index.html
  python3 -I tools/hub/build.py --check    — лише перевірити, що index.html збігається зі збиранням (код виходу 1, якщо ні)
"""
import os, sys

D = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(D, "..", "..", "index.html")


def zibraty():
    r = lambda f: open(os.path.join(D, f), encoding="utf-8").read()
    eng = r("engine.js")
    cut = eng.index("/* ================= Вкладка ================= */")   # допоміжні функції → вкладки → решта механізму
    js = eng[:cut] + "\n" + r("tabs.js") + "\n" + eng[cut:]
    return r("shell.html").replace("{css}", r("style.css")).replace("{script}", js)


html = zibraty()
if "--check" in sys.argv:
    staryi = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
    print("index.html збігається зі збиранням" if staryi == html else "index.html НЕ збігається зі збиранням — правки зроблено поза tools/hub/")
    sys.exit(0 if staryi == html else 1)
open(OUT, "w", encoding="utf-8").write(html)
print(f"index.html: {len(html.encode())} байтів")

#!/usr/bin/env python3
"""Звірки навколо розгортання сайту «Judex» — ПРОЄКТ, не активовано. Доповнює pages_vorota.py (його не змінено).
Автор: В'ячеслав Плескач, 22.12.2026. Код 0 — збіг; 2 — зупинка (також за будь-якої невідомої помилки).

  pasport   --baza <тека> --artefakt <тека> --out <файл>        стан чотирьох файлів (або їх відсутність) і хеші обох дерев
  zhyva     --pasport <файл> --stan baza|nova --url <сайт> [--sprob N --pauza С]   живий сайт = база чи новий випуск; відсутній файл = 404
  paket     --tar <artifact.tar> --pasport <файл> [--sha <SHA-256 паспорта>]       вміст саме того пакета, який розгортається
  sumisnist --teka <тека> [--total N --tab N]                   код вкладки сумісний з даними: немає постанов ВП ВС без типу
"""
import argparse, hashlib, json, os, sys, tarfile, tempfile, time, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pages_vorota import FAILY, Stop, odnokliuchovyi, sha, vidbytok, z_dysku

TYPY = ("по суті", "процесуальна", "кадрова", "додаткова")


def faily(teka):
    d = z_dysku(teka)
    return {f: sha(d[f]) if f in d else None for f in FAILY}


def pasport(a):
    p = {"baza": vidbytok(a.baza)[0], "baza_faily": faily(a.baza), "nova": vidbytok(a.artefakt)[0], "nova_faily": faily(a.artefakt)}
    b = json.dumps(p, ensure_ascii=False, indent=1, sort_keys=True).encode()
    with open(a.out, "xb") as o:
        o.write(b)
    print(sha(b))


def chytaty(p, ochik=None):
    b = open(p, "rb").read()
    if ochik is not None and sha(b) != ochik:
        raise Stop("паспорт не той, що в завданні перевірки")
    x = json.loads(b, object_pairs_hook=odnokliuchovyi)
    if set(x) != {"baza", "baza_faily", "nova", "nova_faily"} or any(set(x[k]) != set(FAILY) for k in ("baza_faily", "nova_faily")):
        raise Stop("паспорт неповний")
    return x


class BezPereadresatsii(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def zapyt(url):
    r = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "judex-zvirka"})
    try:
        with urllib.request.build_opener(BezPereadresatsii).open(r, timeout=60) as o:
            return sha(o.read()) if o.status == 200 else f"HTTP {o.status}"
    except urllib.error.HTTPError as e:
        return None if e.code == 404 else f"HTTP {e.code}"


def zhyva(a):
    och = chytaty(a.pasport)[a.stan + "_faily"]
    for n in range(a.sprob):
        # мітка в адресі — щоб кеш CDN не віддав попередній стан
        rizni = [f for f in FAILY if zapyt(f"{a.url.rstrip('/')}/{f}?zv={time.time_ns()}") != och[f]]
        if not rizni:
            print(f"ЖИВА ВЕРСІЯ = {a.stan}: 4 з 4 (відсутніх {sum(v is None for v in och.values())})")
            return
        if n + 1 < a.sprob:
            time.sleep(a.pauza)
    raise Stop(f"живий сайт ≠ {a.stan}: {rizni}")


def paket(a):
    p = chytaty(a.pasport, a.sha)
    with tempfile.TemporaryDirectory() as t, tarfile.open(a.tar) as z:
        buly = set()
        for m in z:
            n = os.path.normpath(m.name)
            if m.isdir():
                continue
            if not m.isreg() or n.startswith(("/", "..")) or n in buly:
                raise Stop("у пакеті посилання, повтор чи шлях за межі теки")
            buly.add(n)
            os.makedirs(os.path.dirname(os.path.join(t, n)), exist_ok=True)
            with z.extractfile(m) as i, open(os.path.join(t, n), "xb") as o:
                o.write(i.read())
        h, k = vidbytok(t)
        if h != p["nova"] or faily(t) != p["nova_faily"]:
            raise Stop("пакет відрізняється від перевіреного артефакту")
    print(f"ПАКЕТ = перевірений артефакт ({k} файлів)")


def sumisnist(a):
    r = json.load(open(os.path.join(a.teka, FAILY[0]), encoding="utf-8"), object_pairs_hook=odnokliuchovyi)["rishennia"]
    vp = [x for x in r if x["o"] == "ВП ВС"]
    bez, tab = sum(x.get("pt") not in TYPY for x in vp), sum(x["o"] != "ВП ВС" or x.get("pt") == "по суті" for x in r)
    if bez or not vp or (a.total and a.total != len(r)) or (a.tab and a.tab != tab):
        raise Stop(f"код вкладки й дані несумісні: записів {len(r)}, лічильник {tab}, постанов без типу {bez}")
    print(f"СУМІСНО: записів {len(r)}, лічильник {tab}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("pasport"); [p.add_argument("--" + x, required=True) for x in ("baza", "artefakt", "out")]
    p = sp.add_parser("zhyva"); [p.add_argument("--" + x, required=True) for x in ("pasport", "url")]
    p.add_argument("--stan", choices=("baza", "nova"), required=True); p.add_argument("--sprob", type=int, default=1); p.add_argument("--pauza", type=float, default=20)
    p = sp.add_parser("paket"); [p.add_argument("--" + x, required=True) for x in ("tar", "pasport")]; p.add_argument("--sha")
    p = sp.add_parser("sumisnist"); p.add_argument("--teka", required=True); p.add_argument("--total", type=int, default=0); p.add_argument("--tab", type=int, default=0)
    a = ap.parse_args()
    try:
        globals()[a.cmd](a)
    except Stop as e:
        print(f"СТОП: {e}"); sys.exit(2)
    except Exception as e:
        print(f"СТОП: {type(e).__name__}"); sys.exit(2)


if __name__ == "__main__":
    main()

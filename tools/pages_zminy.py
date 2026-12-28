#!/usr/bin/env python3
"""Що змінює випуск сайту «Judex»: перелік для власника в підсумку запуску «Публікація через С5» — до затвердження.
Автор: В'ячеслав Плескач, 28.12.2026. Лише читає дві теки й пише текст; випуску не зупиняє (код завжди 0) і пакета не торкається.

  python3 -I tools/pages_zminy.py --baza <опублікована версія> --artefakt <новий пакет> [--tag <тег опублікованої версії>]

Для кожної вкладки: скільки записів було й стало, скільки додано, змінено, вилучено; чи змінився код сторінки; чи всі джерела
відповіли. Підсумок запуску публічного репозиторію бачать усі, тому про запис — лише дата, номер і держава, суд чи орган
(без прізвищ суддів і назв рішень). Якщо вкладку не вдалося порівняти, про це сказано прямо, а не «змін немає».
"""
import argparse, collections, hashlib, json, os, sys

# ключ вкладки: назва; файли; поле з переліком; id; поля для рядка «дата, номер, держава чи суд»
VKLADKY = (
    ("k", "Зарубіжна конституційна практика", "rishennia", "id", ("date", "number", "country")),
    ("vc", "Висновки Венеційської комісії", "vysnovky", "id", ("date", "ref", "kraina")),
    ("d", "Зарубіжна дисциплінарна практика", "rishennia", "id", ("date", "number", "jurisdiction")),
    ("cj", "Практика Суду ЄС", "rishennia", "id", ("d", "s", "")),
    ("vs", "Практика Верховного Суду", "p", "i", ("d", "ms", "s")),
    ("vk", "Практика ВС — колегії", "p", "i", ("d", "ms", "s")),
    ("dj", "Практика ВС — дайджест ВП ВС", "p", "i", ("d", "ms", "s")),
    ("ua", "Українська дисциплінарна практика", "rishennia", "id", ("d", "n", "o")),
)
DZHERELA = {k: n for k, n, *_ in VKLADKY}
STANY = {"оновлено": "", "попередня копія": "джерело не відповіло або не пройшло перевірку — лишається попередня копія", "немає даних": "даних немає"}
# зрозумілі назви полів, які змінюються масово (переклад вкладки Суду ЄС); решта — як у даних
POLIA = {"cj": {"n": "назва", "nu": "назва українською", "w": "ключові слова", "wu": "ключові слова українською", "zs": "суд, що звернувся",
                "r": "резолютивна частина", "ru": "резолютивна частина українською", "h": "галузі", "z": "значення для України"}}
SKILKY = 12          # стільки записів кожного виду показувати за вкладкою
NEMA = object()


def chytaty(teka, *shliakh):
    with open(os.path.join(teka, *shliakh), encoding="utf-8") as f:
        return json.load(f)


def ye(teka, *shliakh):
    return os.path.isfile(os.path.join(teka, *shliakh))


def richni(teka, k):
    if not ye(teka, "dani", k, "index.json"):
        return []
    return [r for y in chytaty(teka, "dani", k, "index.json")["roky"] for r in chytaty(teka, "dani", k, f"{y}.json")["p"]]


def zapysy(teka, k, pole, id_):
    """{id: запис} або None, коли вкладки в цій версії немає; пошкоджений файл чи повтор id — виняток."""
    if k == "vk":
        if not ye(teka, "dani", "vk", "index.json"):
            return None
        lst = richni(teka, "vk")
    else:
        sh = {"ua": ("ua", "dani.json"), "dj": ("vpvs", "dajdzhest.json")}.get(k, ("dani", f"{k}.json"))
        if not ye(teka, *sh):
            return None
        lst = chytaty(teka, *sh)[pole]
    if k == "cj":
        lst = [dict(r) for r in lst + richni(teka, "cj")]
        orh = {}
        for r in lst:                     # оригінал перекладених резолютивних частин лежить окремо за роками
            y = (r.get("d") or "")[:4]
            if r.get("ru") and "r" not in r:
                if y not in orh:
                    orh[y] = chytaty(teka, "dani", "cj", "oryhinal", f"{y}.json") if ye(teka, "dani", "cj", "oryhinal", f"{y}.json") else {}
                if r[id_] in orh[y]:
                    r["r"] = orh[y][r[id_]]
    out = {r[id_]: r for r in lst}
    if len(out) != len(lst):
        raise ValueError("повтор id")
    if k == "ua" and ye(teka, "ua", "dodatky.json"):
        dod = chytaty(teka, "ua", "dodatky.json")
        out = {i: {**r, "додатки": dod.get(i)} for i, r in out.items()}
    return out


def chysto(v):
    """Значення з даних — у Markdown як звичайний текст: без розмітки, переносів і вставок HTML."""
    s = " ".join(str(v if v is not None else "").split())[:80]
    return "".join("\\" + c if c in "\\`*_{}[]<>()#|!~&@" else c for c in s)


def riadok(r, polia):
    return ", ".join(x for x in (chysto(r.get(p)) for p in polia if p) if x) or "запис без реквізитів"


def perelik(nazva, ids, z, polia, dodatok=lambda i: ""):
    if not ids:
        return []
    ids = sorted(ids, key=lambda i: (str(z[i].get(polia[0]) or ""), str(i)), reverse=True)
    out = [f"\n**{nazva}: {len(ids)}**\n"] + [f"- {riadok(z[i], polia)}{dodatok(i)}" for i in ids[:SKILKY]]
    return out + ([f"- … і ще {len(ids) - SKILKY}"] if len(ids) > SKILKY else [])


def porivniaty(baza, nova, k, pole, id_, polia):
    a, b = zapysy(baza, k, pole, id_), zapysy(nova, k, pole, id_)
    if a is None and b is None:
        return None
    a, b = a or {}, b or {}
    zm = {i: sorted(p for p in a[i].keys() | b[i].keys() if a[i].get(p, NEMA) != b[i].get(p, NEMA)) for i in a.keys() & b.keys() if a[i] != b[i]}
    return {"bulo": len(a), "stalo": len(b), "dodano": b.keys() - a.keys(), "vyluch": a.keys() - b.keys(), "zmineno": zm, "a": a, "b": b, "polia": polia}


def heshi(teka, *shliakhy):
    out = {}
    for s in shliakhy:
        p = os.path.join(teka, s)
        for f in ([p] if os.path.isfile(p) else [os.path.join(d, x) for d, _, fs in os.walk(p) for x in fs]):
            with open(f, "rb") as o:
                out[os.path.relpath(f, teka).replace(os.sep, "/")] = hashlib.sha256(o.read()).hexdigest()
    return out


def rizni(a, b):
    return sorted(f for f in a.keys() | b.keys() if a.get(f) != b.get(f))


def failiv(teka):
    return sum(len(fs) for _, _, fs in os.walk(teka))


def skladaty(baza, nova, tag=""):
    tab, detali, uvaha, usi = [], [], [], 0
    for k, nazva, pole, id_, polia in VKLADKY:
        try:
            r = porivniaty(baza, nova, k, pole, id_, polia)
        except Exception as e:           # одна пошкоджена вкладка не ховає решти
            uvaha.append(f"«{nazva}» не вдалося порівняти ({type(e).__name__}) — перевірити до затвердження")
            tab.append(f"| {nazva} | ? | ? | ? | ? | ? |")
            continue
        if r is None:
            continue
        d, z, v = len(r["dodano"]), len(r["zmineno"]), len(r["vyluch"])
        usi += d + z + v
        tab.append(f"| {nazva} | {r['bulo']} | {r['stalo']} | {d or '—'} | {z or '—'} | {f'**{v}**' if v else '—'} |")
        if v:
            uvaha.append(f"«{nazva}»: вилучено записів — {v}")
        if d + z + v:
            pol = collections.Counter(p for ps in r["zmineno"].values() for p in ps)
            im = lambda p: chysto(POLIA.get(k, {}).get(p, p))
            detali += [f"\n<details><summary>{nazva}: додано {d}, змінено {z}, вилучено {v}</summary>\n"]
            detali += perelik("Вилучено", r["vyluch"], r["a"], polia) + perelik("Додано", r["dodano"], r["b"], polia)
            detali += perelik("Змінено", r["zmineno"], r["b"], polia, lambda i: " — поля: " + ", ".join(im(p) for p in r["zmineno"][i][:8]))
            if pol:
                detali += ["\nЗмінені поля: " + ", ".join(f"{im(p)} — {n}" for p, n in pol.most_common(12))]
            detali += ["\n</details>"]
    try:
        for k, s in sorted(chytaty(nova, "dani", "stan.json")["dzherela"].items()):
            if s.get("stan") != "оновлено":
                uvaha.append(f"«{DZHERELA.get(k, chysto(k))}»: {STANY.get(s.get('stan'), 'стан джерела невідомий')} (остання вдала — {chysto(s.get('ostannia_dobra') or 'невідомо')})")
    except Exception as e:
        uvaha.append(f"стан джерел не прочитано ({type(e).__name__})")
    storinka, skrypty = [rizni(heshi(baza, *x), heshi(nova, *x)) for x in (("index.html",), ("tools", "README.md"))]
    kod = "**змінено** сторінку сайту (index.html)" if storinka else "сторінка сайту та сама"
    if skrypty:
        kod += f"; змінено скрипти й опис: {', '.join(chysto(f) for f in skrypty[:10])}" + (f" і ще {len(skrypty) - 10}" if len(skrypty) > 10 else "")
    out = ["## Що змінить цей випуск", "", f"Порівняно з опублікованою версією{f' {chysto(tag)}' if tag else ''}. До затвердження сайт не змінюється.", ""]
    if uvaha:
        out += ["**⚠ Зверніть увагу:**", ""] + [f"- {x}" for x in uvaha] + [""]
    elif not usi:
        out += ["**Записи вкладок ті самі.**", ""]
    out += [f"- Код: {kod}", f"- Файлів у пакеті: {failiv(baza)} → {failiv(nova)}", "",
            "| Вкладка | Було | Стане | Додано | Змінено | Вилучено |", "|---|---:|---:|---:|---:|---:|"] + tab + detali
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--baza", required=True); ap.add_argument("--artefakt", required=True); ap.add_argument("--tag", default="")
    a = ap.parse_args()
    try:
        t = skladaty(a.baza, a.artefakt, a.tag)
    except Exception as e:
        t = f"## Що змінить цей випуск\n\nПерелік змін не складено ({type(e).__name__}). Перевірку випуску це не скасовує.\n"
        print(f"::warning::Перелік змін не складено: {type(e).__name__}")
    print(t)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as o:
            o.write(t)


if __name__ == "__main__":
    main()

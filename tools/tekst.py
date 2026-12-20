#!/usr/bin/env python3
"""Текстова версія «Judex» (колишня робоча назва — «Case-law: all in one») для ШІ, пошукових систем і читачів без JavaScript.

Автор: В'ячеслав Плескач

Забирає дані вкладок із джерел, адреси яких задає змінна середовища DZHERELA (JSON {"k": …, "d": …, "vs": …, "vk": …, "vc": …, "cj": …}; vc і cj — необов'язкові;
cj — практика Суду ЄС, файл judex-cj.json.gz (gzip розпаковується сам);
в автоматизації — секрет репозиторію, тож адреси не видно ні на сайті, ні в коді), і будує в корені репозиторію:
  dani/           — копії даних для інтерактивної сторінки (k.json, d.json, vs.json; колегії ВС — dani/vk/<рік>.json і dani/vk/index.json;
                    Суд ЄС — dani/cj.json (рішення з року meta.rezoliutyvna_z) і архів dani/cj/<рік>.json, dani/cj/index.json);
  tekst/          — показчики (за роками, судами, категоріями тощо, по 100 записів) і окремі сторінки записів;
  llms.txt        — опис ресурсу для ШІ з посиланнями на показчики;
  dani/csv/<вкладка>.csv, tekst/dani.html — таблиці CSV для Excel (UTF-8 з BOM, роздільник «;») і опис полів JSON;
  sitemap.xml, robots.txt — для пошукових систем.
Пише лише змінені файли й видаляє з tekst/ сторінки записів, яких більше немає. Лише стандартна бібліотека Python.

  DZHERELA='{"k":"https://…",…}' python3 tools/tekst.py
  python3 tools/tekst.py --dzherela <тека з k.json d.json vs.json vk.json [vc.json] [cj.json або cj.json.gz]>   (перевірка без мережі)
"""
import argparse, csv, gzip, hashlib, html, io, json, os, re, sys, urllib.request
from collections import defaultdict, Counter

SITE = "https://prescient-dream.github.io"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tekst")
KEYS = ("k", "d", "vs", "vk")
OPT = ("vc", "cj")       # необов'язкові джерела: без них вкладка лишається з попередньою копією даних
PAGE = 100
E = lambda s: html.escape(str(s if s is not None else ""), quote=True)
fmt = lambda d: ".".join(reversed(str(d)[:10].split("-"))) if d else "—"
R_VS = {1: "Зразкова справа", 2: "Велика Палата", 3: "Об'єднана палата", 4: "Палата", 5: "Колегія суддів", 6: "Нові постанови ВП ВС"}


def fnv(s):
    h = 0x811c9dc5
    for b in s.encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xffffffff
    return f"{h:08x}"


def slug(id_):
    """Те саме правило — у index.html (функція slug): латиниця й цифри; інакше — з хешем."""
    s = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]", "-", str(id_).lower())).strip("-")
    if re.search(r"[^\x00-\x7f]", str(id_)) or len(s) > 80 or not s:
        s = (s[:60].rstrip("-") + "-" if s else "") + fnv(str(id_))
    return s


def vslug(v):
    s = re.sub(r"-+", "-", re.sub(r"[^a-z0-9]", "-", str(v).lower())).strip("-")
    return (s[:40].rstrip("-") + "-" if s else "") + fnv(str(v))[:6]


def rozpakuvaty(b):
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b


def get(src, key, opt=False):
    if src:
        p = os.path.join(src, f"{key}.json")
        if not os.path.exists(p) and os.path.exists(p + ".gz"):
            p += ".gz"
        if opt and not os.path.exists(p):
            return None
        with open(p, "rb") as f:
            return json.loads(rozpakuvaty(f.read()).decode("utf-8"))
    urls = json.loads(os.environ.get("DZHERELA") or "{}")
    if not urls.get(key):
        if opt:
            return None
        sys.exit("Не задано адреси джерел (змінна DZHERELA; в автоматизації — секрет репозиторію DZHERELA)")
    hdr = {"User-Agent": "case-law-all-in-one/tekst"}
    if os.environ.get("DZHERELA_TOKEN"):   # для закритих сховищ: токен лише на читання (секрет DZHERELA_TOKEN)
        hdr["Authorization"] = "Bearer " + os.environ["DZHERELA_TOKEN"]
    req = urllib.request.Request(urls[key], headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(rozpakuvaty(r.read()).decode("utf-8"))
    except Exception as e:     # без адреси джерела в повідомленні: журнал автоматизації публічний
        if opt:
            print(f"::warning::Не вдалося завантажити дані «{key}»: {type(e).__name__} — лишаю попередню копію")
            return None
        sys.exit(f"Не вдалося завантажити дані «{key}»: {type(e).__name__}")


# ---------------- запис файлів ----------------
WRITTEN = set()
CHANGED = 0


def write(rel, text):
    global CHANGED
    p = os.path.join(ROOT, rel)
    WRITTEN.add(os.path.normpath(p))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            if f.read() == text:
                return
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    CHANGED += 1


CSS = ("body{font:16px/1.55 system-ui,sans-serif;max-width:900px;margin:0 auto;padding:16px;color:#111}"
       "a{color:#0057b8}nav{font-size:14px;margin-bottom:10px}h1{font-size:22px;line-height:1.3}"
       "h2{font-size:17px;margin-top:22px}li{margin:6px 0}.m{color:#555;font-size:14px}"
       "dt{font-weight:600;margin-top:10px}dd{margin:2px 0 0 0;white-space:pre-line}")


def page(rel, title, body, crumbs, desc=""):
    nav = " › ".join(f'<a href="/{E(u)}">{E(t)}</a>' if u is not None else E(t) for t, u in crumbs)
    write(rel, f"""<!DOCTYPE html>
<html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)} — Judex</title>
<meta name="author" content="В'ячеслав Плескач">
<meta name="description" content="{E(desc or title)}">
<link rel="canonical" href="{SITE}/{E(rel)}">
<link rel="stylesheet" href="/tekst/s.css"></head><body>
<nav>{nav}</nav>
{body}
<p class="m">Judex — текстова версія. Укладач (автор ресурсу): В'ячеслав Плескач. Інтерактивна сторінка з пошуком і фільтрами: <a href="{SITE}/">{SITE}/</a></p>
</body></html>
""")


# ---------------- вкладки ----------------
def tab_k(d):
    recs = d.get("rishennia", [])
    meta = d.get("meta", {})
    def fields(r):
        return [
            ("Суд", f"{r.get('court_name','')} ({r.get('country','')})"),
            ("Дата рішення", fmt(r.get("date"))), ("Номер", r.get("number")), ("Вид рішення", r.get("kind_uk")),
            ("Результат", r.get("result")), ("Предмет перевірки", r.get("act_uk")),
            ("Короткий зміст", r.get("summary_uk")), ("Резолютивна частина (переклад)", r.get("operative_uk")),
            ("Категорія", " · ".join(r.get("kategorii") or [])), ("Принципи", " · ".join(r.get("pryntsypy") or [])),
            ("Ключові слова", " · ".join(r.get("keywords_uk") or [])), ("Примітка", r.get("note")),
        ]
    return dict(
        key="k", hash="konstytutsiina", name="Зарубіжна конституційна практика", unit="рішень",
        about="Рішення конституційних судів 22 держав по суті щодо конституційності законів, підзаконних актів і міжнародних договорів (з 01.06.2026); короткий зміст і переклад резолютивної частини українською.",
        freq="щотижня, у п'ятницю ввечері", updated=meta.get("updated", ""),
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("date", ""), title=lambda r: r.get("title_uk", ""),
        line=lambda r: f"{r.get('country','')}, {r.get('number','')} — {r.get('result','')}",
        facets=[("sud", "Суд (держава)", lambda r: [r.get("country", "")]),
                ("kategoriia", "Категорія", lambda r: r.get("kategorii") or []),
                ("pryntsyp", "Принцип", lambda r: r.get("pryntsypy") or []),
                ("rezultat", "Результат", lambda r: [r.get("result", "")])],
        fields=fields,
        links=lambda r: [("Сторінка рішення на сайті суду", r.get("url")), ("Текст рішення (оригінал)", r.get("doc_url") if r.get("doc_url") != r.get("url") else None)],
        cite=lambda r: f"{r.get('court_name','')} ({r.get('country','')}), {re.sub(r'\s*\(.*\)$', '', r.get('kind_uk') or '') + ' ' if r.get('kind_uk') else ''}від {fmt(r.get('date'))} № {r.get('number','')} — {r.get('title_uk','')}.{' ' + r['url'] if r.get('url') else ''}",
        note="Короткий зміст і переклад підготовлено автоматизовано й не є офіційним перекладом: перед використанням звіряйте з оригіналом рішення.",
    )


def tab_vc(d):
    recs = d.get("vysnovky", [])
    meta = d.get("meta", {})
    def fields(r):
        return [
            ("Країна", r.get("kraina")), ("Вид документа", r.get("kind_uk")), ("Номер", r.get("ref")), ("Справа", r.get("sprava")),
            ("Дата ухвалення або схвалення", fmt(r.get("date"))), ("Пленарна сесія", r.get("plenary_uk")), ("Порядок ухвалення", r.get("adoption_uk")),
            ("Статус", r.get("status")), ("Хто звернувся", r.get("requested_by_uk")), ("Назва мовою оригіналу", r.get("title_en")),
            ("Короткий зміст", r.get("summary_uk")), ("Ключові рекомендації", "\n".join("— " + x for x in r.get("recommendations_uk") or [])),
            ("Категорія", " · ".join(r.get("kategorii") or [])), ("Ключові слова", " · ".join(r.get("keywords_uk") or [])),
            ("Пов'язані документи", ", ".join(r.get("pov_yazani") or [])), ("Примітка", r.get("note")),
        ]
    return dict(
        key="vc", hash="venetsiiska", name="Висновки Венеційської комісії", unit="документів",
        about="Висновки, доповіді, amicus curiae та інші документи Європейської комісії «За демократію через право» (Венеційської комісії) серій CDL-AD (ухвалені Комісією висновки й доповіді) і CDL-PI (публічна інформація: невідкладні висновки до схвалення на пленарній сесії, збірники, відомості про виконання) з 2020 року; короткий зміст і ключові рекомендації українською.",
        freq="щодня вранці (нові документи — переважно після пленарних сесій у березні, червні, жовтні й грудні)", updated=meta.get("updated", ""),
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("date", ""), title=lambda r: r.get("title_uk") or r.get("title_en", ""),
        line=lambda r: ", ".join(x for x in (r.get("kraina"), r.get("kind_uk"), r.get("ref")) if x),
        facets=[("kraina", "Країна", lambda r: [r.get("kraina") or "Загальні документи (без країни)"]),
                ("kategoriia", "Категорія", lambda r: r.get("kategorii") or []),
                ("vyd", "Вид документа", lambda r: [r.get("kind_uk", "")])],
        fields=fields,
        links=lambda r: [("Сторінка справи на сайті Венеційської комісії", r.get("url_spravy"))] + [(f"Текст документа ({m.get('nazva','')})", m.get("pdf")) for m in r.get("movy") or []],
        cite=lambda r: f"Венеційська комісія, {r.get('kind_uk') or 'документ'} {r.get('ref','')}{' (справа № ' + r['sprava'] + ')' if r.get('sprava') else ''}{' від ' + fmt(r.get('date')) if r.get('date') else ''} — {r.get('title_uk') or r.get('title_en','')}.{' ' + r['doc_url'] if r.get('doc_url') else ''}",
        note="Короткий зміст і переклад підготовлено автоматизовано й не є офіційним перекладом: перед використанням звіряйте з текстом документа.",
    )


def tab_d(d):
    recs = d.get("rishennia", [])
    meta = d.get("meta", {})
    def fields(r):
        return [
            ("Орган", r.get("body")), ("Юрисдикція", r.get("jurisdiction") or r.get("country")),
            ("Дата рішення", fmt(r.get("date")) + (" (приблизна)" if r.get("date_approx") else "")), ("Номер", r.get("number")),
            ("Вид рішення", r.get("kind_uk")), ("Суддя", ", ".join(x for x in [r.get("judge"), r.get("judge_position_uk")] if x)),
            ("Вид порушення", " · ".join(r.get("kategorii") or [])), ("Порушення", r.get("misconduct_uk")),
            ("Стягнення", r.get("sanction_uk") or r.get("sanction")), ("Короткий зміст", r.get("summary_uk")),
            ("Ключові слова", " · ".join(r.get("keywords_uk") or [])), ("Примітка", r.get("note")),
        ]
    return dict(
        key="d", hash="dystsyplinarna", name="Зарубіжна дисциплінарна практика щодо суддів", unit="рішень",
        about="Рішення дисциплінарних органів і судів щодо суддів — США (штати й федеральні суди), Литва, Чехія, Словаччина, Латвія, Фінляндія, Онтаріо — з 2024 року; короткий зміст українською.",
        freq="щомісяця, 1-го числа", updated=meta.get("updated", ""),
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("date", ""), title=lambda r: r.get("title_uk", ""),
        line=lambda r: f"{r.get('jurisdiction') or r.get('country','')}, {r.get('number','')} — {r.get('sanction','')}",
        facets=[("yurysdyktsiia", "Юрисдикція", lambda r: [r.get("jurisdiction") or r.get("country", "")]),
                ("stiahnennia", "Стягнення", lambda r: [r.get("sanction", "")]),
                ("porushennia", "Вид порушення", lambda r: r.get("kategorii") or [])],
        fields=fields,
        links=lambda r: [("Текст рішення (оригінал)", r.get("doc_url")), ("Сторінка джерела", r.get("url") if r.get("url") != r.get("doc_url") else None)],
        cite=lambda r: f"{(r.get('body') or '').split(' — ')[-1]}{' (' + r['jurisdiction'] + ')' if r.get('jurisdiction') else ''}, {r.get('number','')}, {fmt(r.get('date'))}{', суддя ' + r['judge'] if r.get('judge') else ''} — {r.get('title_uk','')}.{' ' + (r.get('doc_url') or r.get('url')) if (r.get('doc_url') or r.get('url')) else ''}",
        note="Рішення латвійських органів подано без імен суддів. Короткий зміст підготовлено автоматизовано й не є офіційним перекладом.",
    )


MIS_R = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"]
EURLEX = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:"
CURIA = "https://curia.europa.eu/juris/liste.jsf?num="


def data_slovamy(d):
    try:
        return f"{int(d[8:10])} {MIS_R[int(d[5:7]) - 1]} {d[:4]} року"
    except (ValueError, IndexError):
        return fmt(d)


def cj_arkhiv():
    """Архів практики Суду ЄС попередніх років з поточної копії на сайті (коли джерело недоступне)."""
    ix = os.path.join(ROOT, "dani", "cj", "index.json")
    if not os.path.exists(ix):
        return []
    out = []
    for y in json.load(open(ix, encoding="utf-8")).get("roky", []):
        f = os.path.join(ROOT, "dani", "cj", f"{y}.json")
        if os.path.exists(f):
            out += json.load(open(f, encoding="utf-8")).get("p", [])
    return out


def zapysaty_cj(x, dump):
    """Суд ЄС: dani/cj.json — рішення з року meta.rezoliutyvna_z (вантажиться одразу); старіші — dani/cj/<рік>.json (кнопка «+ Архів»)."""
    meta = dict(x.get("meta") or {})
    z = str(meta.get("rezoliutyvna_z") or "2020")
    osn = [r for r in x["rishennia"] if (r.get("d") or "") >= z]
    roky = defaultdict(list)
    for r in x["rishennia"]:
        if (r.get("d") or "") < z:
            roky[(r.get("d") or "")[:4] or "bez-daty"].append({k: v for k, v in r.items() if k != "r"})
    tsyfry = sorted(y for y in roky if y.isdigit())
    meta.update(arkhiv=sum(len(v) for v in roky.values()), arkhiv_vid=tsyfry[0] if tsyfry else "", arkhiv_do=tsyfry[-1] if tsyfry else "")
    write("dani/cj.json", dump({"meta": meta, "haluzi": x.get("haluzi", []), "derzhavy": x.get("derzhavy", {}), "rishennia": osn}))
    for y, lst in roky.items():
        write(f"dani/cj/{y}.json", dump({"p": lst}))
    write("dani/cj/index.json", dump({"roky": sorted(roky, reverse=True), "kilkist": {y: len(v) for y, v in roky.items()}}))
    print(f"Суд ЄС: {len(osn)} рішень з {z} р. у dani/cj.json, архів — {meta['arkhiv']} ({len(roky)} файлів за роками)")


def tab_cj(d):
    recs = d.get("rishennia", [])
    meta = d.get("meta", {})
    hn = {h[0]: h[1] for h in d.get("haluzi", [])}
    dz = d.get("derzhavy", {})
    zn = meta.get("znachennia", {})
    sud = lambda r: "Загальний суд ЄС" if r.get("u") == "T" else "Суд ЄС"
    spravy = lambda r: r.get("ss") or [r.get("s", "")]
    stan = {"reziume": "англійською і французькою опубліковано лише резюме", "nema": "тексту англійською чи французькою немає (лише мовою провадження)"}

    def fields(r):
        return [
            ("Суд", sud(r)), ("Склад суду", r.get("k")),
            ("Номер справи", ", ".join(spravy(r))), ("Вид провадження", "; ".join(r.get("p") or [])),
            ("Держава", ", ".join(dz.get(g, g) for g in r.get("g") or [])), ("Сторони (англійською)", r.get("n")),
            ("Ключові слова (англійською)", r.get("w")), ("Галузі права", " · ".join(hn.get(h, h) for h in r.get("h") or [])),
            ("Значення для України", " · ".join(f"{z} — {zn.get(z, z)}" for z in r.get("z") or [])),
            ("Суддя-доповідач", r.get("dp")), ("Генеральний адвокат", r.get("ga")), ("ECLI", r.get("e")), ("CELEX", r.get("id")),
            ("Рішень Суду ЄС, що посилаються на це рішення", r.get("i")),
            ("Текст рішення", "; ".join(x for x in (stan.get(r.get("t")), "опубліковано витяг" if r.get("v") else "",
                                                       "лише французькою" if r.get("m") == "fra" else "") if x)),
            ("Резолютивна частина (мовою тексту рішення)", r.get("r")),
        ]

    def cite(r):
        ss = spravy(r)
        sp = f"у справах {', '.join(ss[:-1])} і {ss[-1]}" if len(ss) > 1 else f"у справі {ss[0]}"
        return (f"рішення {sud(r)}{' (' + r['k'] + ')' if r.get('k') else ''} від {data_slovamy(r.get('d', ''))} {sp}"
                f"{' «' + r['n'] + '»' if r.get('n') else ''}{', ' + r['e'] if r.get('e') else ''}. {EURLEX}{r['id']}")
    return dict(
        key="cj", hash="sud-ies", name="Практика Суду ЄС", unit="рішень",
        about="Рішення Суду Європейського Союзу і Загального суду ЄС за весь час (з відкритих даних Бюро публікацій ЄС — CELLAR, EUR-Lex): реквізити, склад суду, вид провадження, держава, сторони й ключові слова (англійською), галузі права, значення для України, резолютивна частина (для рішень з 2020 року, мовою тексту рішення).",
        freq="щотижня, у неділю", updated=meta.get("onovleno", ""), inline=True,
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("d", ""),
        title=lambda r: f"{', '.join(spravy(r))}{' — ' + r['n'] if r.get('n') else ''}",
        line=lambda r: ", ".join(x for x in (sud(r), r.get("k"), "; ".join(r.get("p") or [])) if x),
        facets=[("haluz", "Галузь права", lambda r: [hn.get(h, h) for h in r.get("h") or []]),
                ("znachennia", "Значення для України", lambda r: [f"{z} — {zn.get(z, z)}" for z in r.get("z") or []]),
                ("derzhava", "Держава", lambda r: [dz.get(g, g) for g in r.get("g") or []])],
        fields=fields,
        # на сторінках за датою — без того, що вже є в заголовку й рядку під ним, і без кількості посилань
        # (вона щотижня змінюється в старих рішеннях — сторінки минулих років переписувалися б щоразу)
        fields_inline=lambda r: [(k, v) for k, v in fields(r) if k not in ("Суд", "Склад суду", "Вид провадження",
                                 "Сторони (англійською)", "Рішень Суду ЄС, що посилаються на це рішення") and not (k == "Номер справи" and not r.get("ss"))],
        links=lambda r: [("Текст на EUR-Lex", EURLEX + r["id"]), ("Справа на CURIA", CURIA + urllib.request.quote(r.get("s", ""), safe=""))],
        cite=cite,
        note="Джерело: " + (meta.get("dzherelo") or "Бюро публікацій Європейського Союзу (CELLAR, EUR-Lex), © Європейський Союз") + ". Галузі права й значення для України визначено автоматично.",
    )


def tab_vs(d, k, dj=None):
    meta = d["meta"]
    recs = d["p"] + k["p"] + ((dj or {}).get("p") or [])     # dj — нові постанови ВП ВС з дайджесту (vpvs/dajdzhest.json)
    HN, HG = {}, {}
    for g, l in meta["taksonomiia"].items():
        for c, n in l:
            HN[c] = n; HG[c] = g
    typy = meta["typy"]
    fd = lambda s: f"{s[8:10]}.{s[5:7]}.{s[:4]}" if s else ""

    def main_doc(x):
        ds = x.get("ds") or []
        return next((q for q in ds if q[0] == x.get("ms") and q[1] == x.get("d")), ds[0] if ds else None)

    def docs(x):
        out = []
        for q in x.get("ds") or []:
            q = list(q) + [""] * (6 - len(q))         # записи дайджесту ВП ВС мають 5 полів (без позначки відступу)
            s = f"{fd(q[1])} · справа № {q[0]}" + (f" · провадження № {q[2]}" if q[2] else "") + (f" · {q[3]}" if q[3] else "")
            if q[4]: s += f" · ЄДРСР: https://reyestr.court.gov.ua/Review/{q[4]}"
            if q[5] == 1: s += " — постанова, якою відступлено від позиції"
            if q[5] == 2: s += " — постанова, від висновку якої відступлено"
            out.append(s)
        return "\n".join(out)

    # восьмий елемент — ідентифікація акта в базі lpd (з 20.12.2026); «ідентифіковано…» і порожній — без примітки
    AKT_VS = {"ймовірно": "акт — ймовірно, звірити в ЄДРСР", "не знайдено в базі": "постанову в базі не знайдено"}

    def vlist(lst):
        return "\n".join(f"{(v[2] or '')} {fd(v[1]) or 'дата не встановлена'} · справа № {v[0]}" + (f" · ЄДРСР: https://reyestr.court.gov.ua/Review/{v[4]}" if v[4] else "")
                         + (f" · позиція #{v[6]}" if v[6] else "") + (" (ймовірно)" if v[5] == "ймовірно" else "")
                         + (f" ({AKT_VS[v[7]]})" if len(v) > 7 and v[7] in AKT_VS else "") for v in lst or [])

    def fields(x):
        if x.get("dg"):
            return [("Рівень", R_VS[6]), ("Суд", "Велика Палата Верховного Суду"), ("Юрисдикція", x.get("y")),
                    ("Вид документа", x.get("vr")), ("Результат", x.get("rz")), ("Відступ від висновку", "так" if x.get("c") == "містить відступ" else ""),
                    ("Короткий зміст", x.get("x")), ("Рішення", docs(x)), ("Оприлюднено", fd(x.get("op")))]
        f = [("Рівень", R_VS.get(x["r"])), ("Суд", x.get("s")), ("Юрисдикція", x.get("y")),
             ("Тип питання", typy.get(x.get("t"), x.get("t")) + (": " + x["pt"] if x.get("pt") else "")),
             ("Галузі", " · ".join(HN.get(h, h) for h in x.get("h") or [])), ("Чинність", x.get("c")),
             ("Розмітка", "перевірено вручну" if x.get("v") else (f"автоматична, надійність {x.get('nd')}" if x.get("nd") else "")),
             ("Резюме", x.get("z")), ("Текст позиції", x.get("x")), ("Рішення", docs(x) or "Реквізити рішення в Базі не зазначено")]
        if x.get("dr"):
            f.append(("Примітка до реквізитів", ("Ймовірно: " if x["dr"][0] == "ймовірно" else "") + "рішення в Базі lpd не зазначено; встановлено за оглядом ВС і звірено з ЄДРСР. " + x["dr"][1]))
        if x.get("c") == "від неї відступлено": f.append(("Відступлено в постанові", vlist(x.get("vu")) or "не встановлено"))
        if x.get("c") == "містить відступ": f.append(("Відступлено від висновків у постановах", vlist(x.get("vv")) or "не встановлено"))
        f.append(("Рубрики lpd", "; ".join(x.get("rb") or [])))
        return f

    def cite(x):
        q = main_doc(x)
        if x.get("dg") and q:
            return f"Велика Палата Верховного Суду, постанова від {fd(q[1])} у справі № {q[0]}{' (провадження № ' + q[2] + ')' if q[2] else ''} — {x['n']}. https://reyestr.court.gov.ua/Review/{q[4]}"
        kind = "рішення" if x["r"] == 1 else "постанова"
        who = "Велика Палата Верховного Суду" if x["r"] == 2 else f"Верховний Суд у складі {({3: 'об' + chr(39) + 'єднаної палати', 4: 'палати'}).get(x['r'], 'колегії суддів')} {x.get('s','')}"
        tail = f"{who}, {kind} від {fd(q[1])} у справі № {q[0]}{' (провадження № ' + q[2] + ')' if q[2] else ''}." if q else "Реквізити рішення в Базі не зазначено."
        return f"Правова позиція: «{x['n']}». {tail} https://lpd.court.gov.ua/legal-position/{x['i']}"

    o = (meta.get("onovleno") or "").split(".")
    return dict(
        key="vs", hash="vs", name="Практика Верховного Суду (зразкові справи, Велика Палата, об'єднані палати, палати, колегії суддів)", unit="позицій",
        about="Правові позиції Верховного Суду з Бази правових позицій (lpd.court.gov.ua): зразкові справи, Велика Палата, об'єднані палати, палати; позиції колегій суддів — з автоматичною розміткою. Розділ «Нові постанови ВП ВС» — постанови Великої Палати з ЄДРСР (reyestr.court.gov.ua) з автоматизованим коротким змістом, до появи позицій у Базі.",
        freq="позиції lpd — щотижня, у вівторок уранці; нові постанови ВП ВС — у вівторок, четвер і суботу", updated=f"{o[2]}-{o[1]}-{o[0]}" if len(o) == 3 else "",
        recs=recs, id=lambda x: str(x["i"]), date=lambda x: x.get("d", ""), title=lambda x: x["n"],
        line=lambda x: f"{R_VS.get(x['r'])}, {x.get('s','')}" + (f", справа № {x['ms']}" if x.get("ms") else "") + (f" — {x['c']}" if x.get("c") and x["c"] != "чинна" else ""),
        facets=[("riven", "Рівень", lambda x: [R_VS.get(x["r"], "")]),
                ("sud", "Суд (зразкові справи, ВП, ОП, палати)", lambda x: [x.get("s", "")] if x["r"] <= 4 else []),
                ("typ", "Тип питання", lambda x: [typy.get(x.get("t"), x.get("t", ""))] if x.get("t") else []),
                ("haluz", "Галузь", lambda x: [f"{HG.get(h,'')}: {HN.get(h, h)}" for h in x.get("h") or []]),
                ("vidstup", "Відступи від практики", lambda x: [x["c"]] if x.get("c") in ("містить відступ", "від неї відступлено") else [])],
        fields=fields,
        links=lambda x: [("Постанова в ЄДРСР", f"https://reyestr.court.gov.ua/Review/{str(x['i'])[2:]}")] if x.get("dg")
                         else [(f"Позиція на lpd.court.gov.ua (#{x['i']})", f"https://lpd.court.gov.ua/legal-position/{x['i']}")],
        cite=cite,
        note="Класифікацію зразкових справ, ВП, ОП і палат перевірено вручну; позиції колегій суддів розмічено автоматично. Неофіційна копія; чинний текст — на lpd.court.gov.ua і в ЄДРСР.",
    )


def tab_ua(d):
    meta = d.get("meta", {})
    temy, org, kvs = meta.get("temy", {}), meta.get("orhany", {}), meta.get("kvalifikatsii", {})
    sh = {"1дп": "1ДП", "2дп": "2ДП", "3дп": "3ДП", "ВРП": "ВРП", "ВП ВС": "ВП ВС"}
    recs = d.get("rishennia", [])
    by = {r["id"]: r for r in recs}
    rid = lambda i: (i or "").split(":", 1)[-1].replace(":", ", ")

    def chain(r):
        out = []
        if r.get("dp"): out.append(f"рішення Дисциплінарної палати № {rid(r['dp'])}")
        elif r.get("dpn"): out.append(f"рішення Дисциплінарної палати № {r['dpn']}")
        v = r.get("vrp")
        for i in (v if isinstance(v, list) else ([v] if v else [])):
            x = by.get(i, {}); out.append(f"рішення ВРП № {rid(i)}" + (f" від {fmt(x.get('d'))} — {x.get('v','')}" if x else ""))
        if r.get("vp"):
            x = by.get(r["vp"], {}); out.append(f"постанова ВП ВС № {x.get('n','')} від {fmt(x.get('d'))}" + (f" — рішення ВРП {x['dv']}" if x.get("dv") else ""))
        if r.get("dpx"): out.append(f"рішення Дисциплінарної палати № {rid(r['dpx'])}")
        for i in r.get("vpx") or []:
            x = by.get(i, {}); out.append(f"постанова ВП ВС № {x.get('n','')} від {fmt(x.get('d'))}")
        return "\n".join(out) + ("\n(встановлено автоматично за номером рішення в назві чи тексті)" if out else "")

    def fields(r):
        return [("Орган", org.get(r["o"], r["o"])), ("Дата", fmt(r.get("d"))), ("Номер", r.get("n")), ("Провадження", r.get("pr")),
                ("Суд", r.get("s")), ("Результат", "; ".join([r.get("rs", "") + (" (щодо інших суддів — відмовлено у притягненні)" if r.get("zm") else "")] + [x for x in r.get("rz") or [] if x not in r.get("rs", "") and x not in ("притягнуто", "відмовлено у притягненні", "залишено без змін", "скасовано", "змінено", "рішення залишено без змін", "рішення скасовано")]).strip("; ")),
                ("Короткий зміст", r.get("rez")), ("Стягнення", "; ".join(r.get("stj") or [])),
                ("Ключові позиції", "\n".join("— " + x for x in r.get("poz") or [])),
                ("Кваліфікація (ч. 1 ст. 106 Закону «Про судоустрій і статус суддів»)", "; ".join(
                    (lambda k: k + (" — " + kvs[k] if kvs.get(k) else ""))(x.replace(" ч. 1 ст. 106", "")) for x in r.get("kv") or [])),
                ("Теми", " · ".join(temy.get(t, t) for t in r.get("tm") or [])),
                ("Історія справи" + (" (повторний розгляд після скасування ВП ВС)" if r.get("povt") else ""), "\n".join(
                    f"{i + 1}) {sh.get(by[x]['o'], by[x]['o'])}, {fmt(by[x].get('d'))} № {by[x].get('n','')} — {by[x].get('rs','')}" + (" (це рішення)" if x == r["id"] else "")
                    for i, x in enumerate(r.get("lan") or []) if x in by) if len(r.get("lan") or []) > 1 else ""),
                ("Ланцюжок перегляду", chain(r) if len(r.get("lan") or []) <= 1 else "")]

    def links(r):
        return [("Сторінка рішення на hcj.gov.ua", r.get("hcj")), ("Текст рішення (hcj.gov.ua)", r.get("hcjf")),
                ("Текст постанови в ЄДРСР", r.get("edrsr"))] + \
               [(f"Окрема думка {i + 1} (hcj.gov.ua)", u) for i, u in enumerate(r.get("od") or []) if "hcj.gov.ua" in u]

    def cite(r):
        kind = "постанова" if r["o"] == "ВП ВС" else "рішення"
        u = r.get("hcj") or r.get("edrsr") or ""
        return f"{org.get(r['o'], r['o'])}, {kind} від {fmt(r.get('d'))} № {r.get('n','')}{' (провадження № ' + r['pr'] + ')' if r.get('pr') else ''} — {r.get('t','')}{' ' + u if u else ''}"

    return dict(
        key="ua", hash="ua", name="Українська дисциплінарна практика щодо суддів (Дисциплінарні палати, ВРП, Велика Палата ВС)", unit="рішень",
        about="Рішення Дисциплінарних палат Вищої ради правосуддя по суті, рішення ВРП за скаргами на них і постанови Великої Палати Верховного Суду в дисциплінарних справах суддів, з ланцюжками перегляду. Суддів названо першою літерою прізвища.",
        freq="постанови ВП ВС — у вівторок, четвер і суботу; рішення ДП і ВРП — щовівторка з відкритих даних ВРП (із затримкою 1–2 місяці)", updated=meta.get("onovleno", ""),
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("d", ""), title=lambda r: r.get("t", ""),
        line=lambda r: f"{sh.get(r['o'], r['o'])} № {r.get('n','')} — {r.get('rs') or '; '.join(r.get('rz') or [])}" + (f"; {', '.join(r['stj'])}" if r.get("stj") else ""),
        facets=[("orhan", "Орган", lambda r: [org.get(r["o"], r["o"])]),
                ("vyd", "Вид рішення", lambda r: [r.get("v", "")]),
                ("kvalifikatsiia", "Кваліфікація (ч. 1 ст. 106 Закону)", lambda r: r.get("kv") or []),
                ("tema", "Тема", lambda r: [temy.get(t, t) for t in r.get("tm") or []])],
        fields=fields, links=links, cite=cite,
        note="Знеособлено: суддю названо першою літерою прізвища; імен скаржників немає. Ланцюжки встановлено автоматично. Чинний текст — на hcj.gov.ua і в ЄДРСР.",
    )


# ---------------- опис полів JSON і CSV для Excel ----------------
POLIA = [
    ("ua/dani.json", "Українська дисциплінарна практика щодо суддів", "rishennia", [
        ("id", "ідентифікатор запису: «орган:номер» (для постанов ВП ВС — «ВП ВС:номер справи:дата»)"),
        ("o", "орган: 1дп, 2дп, 3дп — Перша, Друга, Третя Дисциплінарні палати ВРП; ВРП — Вища рада правосуддя (за скаргами на рішення палат); ВП ВС — Велика Палата Верховного Суду"),
        ("d", "дата рішення (РРРР-ММ-ДД)"), ("n", "номер рішення (для ВП ВС — номер справи)"), ("pr", "номер провадження ВП ВС"),
        ("t", "назва рішення (суддю названо першою літерою прізвища)"), ("s", "суд, у якому працює суддя"),
        ("v", "вид рішення: для палат — притягнення, відмова у притягненні тощо; для ВРП — залишено без змін, скасовано, скасовано частково, змінено"),
        ("rz", "результати за текстом назви рішення (список)"), ("rs", "стандартний результат (фільтр «Результат»)"),
        ("zm", "1 — змішане рішення палати: частину суддів притягнуто, щодо інших відмовлено у притягненні (з 20.12.2026)"),
        ("dv", "для ВП ВС: що сталося з рішенням ВРП — без змін, скасовано, скасовано частково, ухвалу без змін, ухвалу скасовано"),
        ("stj", "дисциплінарні стягнення з резолютивної частини (список)"),
        ("kv", "кваліфікація: пункти ч. 1 ст. 106 Закону «Про судоустрій і статус суддів», за якими відкривалася справа, напр. «п. 1 «а» ч. 1 ст. 106»; короткий зміст пунктів — meta.kvalifikatsii"),
        ("tm", "коди тем; назви — meta.temy"), ("rez", "короткий зміст рішення"), ("poz", "ключові позиції ВП ВС з номерами пунктів (для постанов)"),
        ("hcj", "сторінка рішення на hcj.gov.ua"), ("hcjf", "файл тексту рішення на hcj.gov.ua"), ("edrsr", "постанова ВП ВС у ЄДРСР"),
        ("od", "окремі думки — файли на hcj.gov.ua (список)"),
        ("dp", "для рішення ВРП: id рішення палати, яке переглядалося"), ("dpn", "для рішення ВРП: номер рішення палати з тексту, якщо самого рішення немає серед записів"),
        ("vrp", "для рішення палати — id рішень ВРП за скаргами на нього (список); для постанови ВП ВС — id рішення ВРП, що переглядалося (рядок)"),
        ("vp", "для рішення ВРП: id постанови ВП ВС, якою його переглянуто"),
        ("dpx", "для постанови ВП ВС: id рішення палати, якщо постанова стосується його напряму"), ("vpx", "для рішення палати: id таких постанов ВП ВС (список)"),
        ("lan", "історія справи: id усіх пов'язаних рішень у хронологічному порядку"), ("povt", "1 — справу розглядали повторно після скасування рішення ВРП Великою Палатою ВС"),
        ("a", "дата додавання запису на вкладку (з 12.12.2026; у записів, що були на вкладці раніше, поля немає) — для порядку «Спершу останні додані»"),
    ], "meta: onovleno — дата оновлення; temy — назви тем; orhany — назви органів; kvalifikatsii — короткий зміст пунктів ч. 1 ст. 106; kilkist — кількість записів за органами; nabir — дата, до якої охоплюють відкриті дані ВРП"),
    ("dani/vs.json", "Практика Верховного Суду: зразкові справи, Велика Палата, об'єднані палати, палати", "p", [
        ("i", "номер позиції в Базі правових позицій ВС: https://lpd.court.gov.ua/legal-position/<i>; для нових постанов ВП ВС (vpvs/dajdzhest.json) — «dg<номер документа в ЄДРСР>»"),
        ("d", "дата основного рішення"), ("ms", "номер справи основного рішення"),
        ("r", "рівень: 1 — зразкова справа, 2 — Велика Палата, 3 — об'єднана палата, 4 — палата, 5 — колегія суддів, 6 — нова постанова ВП ВС"),
        ("s", "суд (КАС, КГС, КЦС, ККС, Велика Палата)"), ("y", "юрисдикція"),
        ("t", "тип питання (коди — meta.typy: Ю — юрисдикція, ПП — процесуальне право, МП — матеріальне право, СС — статус суддів)"), ("pt", "уточнення типу питання"),
        ("h", "коди галузей; назви й групи — meta.taksonomiia"), ("c", "чинність: «чинна», «містить відступ», «від неї відступлено»"), ("p", "позначка Бази (напр. «З відступом», «Змінено»)"),
        ("n", "назва позиції"), ("x", "текст позиції (для нових постанов ВП ВС — короткий зміст)"), ("z", "резюме позиції"),
        ("v", "true — класифікацію перевірено вручну"), ("nd", "надійність автоматичної розмітки (колегії)"), ("rb", "рубрики Бази (список)"),
        ("ds", "рішення: [номер справи, дата, номер провадження, склад, номер документа в ЄДРСР, відступ: 1 — постанова, якою відступлено; 2 — постанова, від висновку якої відступлено]"),
        ("vu", "постанови, якими від позиції відступлено: [номер справи, дата, склад, суд, номер у ЄДРСР, «ймовірно» / «підтверджено» (зв'язок), номер позиції, "
               "ідентифікація акта в базі — «ідентифіковано», «ідентифіковано (ЄДРСР)», «ймовірно» (дати в тексті немає або постанов кілька), «не знайдено в базі»; "
               "порожньо чи немає — дані до 20.12.2026]"),
        ("vv", "постанови, від висновків яких відступлено в цій позиції (той самий формат)"), ("dr", "примітка до реквізитів: [ступінь певності, текст]"),
        ("a", "дата оприлюднення позиції в Базі правових позицій ВС — для порядку «Спершу останні додані»"),
    ], "meta: onovleno — дата оновлення; taksonomiia — галузі за групами; typy — типи питань; kolehii — кількість позицій колегій (dani/vk/<рік>.json, ті самі поля)"),
    ("vpvs/dajdzhest.json", "Нові постанови Великої Палати ВС (розділ вкладки «Практика Верховного Суду»)", "p", [
        ("i", "ідентифікатор «dg<номер документа в ЄДРСР>»"), ("dg", "1 — запис розділу «Нові постанови ВП ВС»"), ("r", "рівень (6)"), ("s", "суд"), ("y", "юрисдикція"),
        ("d", "дата постанови"), ("ms", "номер справи"), ("n", "назва (суть питання)"), ("x", "короткий зміст"), ("rz", "результат"),
        ("op", "дата оприлюднення в ЄДРСР"), ("vr", "вид документа"), ("c", "«містить відступ», якщо ВП відступила від висновку"),
        ("ds", "реквізити: [номер справи, дата, номер провадження, вид, номер документа в ЄДРСР]"), ("t, h, rb", "тип питання, галузі, рубрики (зазвичай порожні)"),
    ], ""),
    ("dani/cj.json", "Практика Суду ЄС (Суд і Загальний суд ЄС)", "rishennia", [
        ("id", "CELEX (напр. 62019CJ0791)"), ("s", "номер справи (C-… — Суд, T-… — Загальний суд)"), ("ss", "номери всіх об'єднаних справ (список)"),
        ("d", "дата рішення"), ("u", "суд: C — Суд ЄС, T — Загальний суд ЄС"), ("k", "склад суду (Велика палата, повний склад, палата)"),
        ("p", "вид провадження (список)"), ("g", "держава (коди ISO 3166-1 alpha-3; назви — derzhavy): у преюдиційних справах — держава суду, що звернувся; у позовах про невиконання зобов'язань — держава-відповідач"),
        ("n", "сторони (англійською)"), ("w", "ланцюжок ключових слів (англійською; є не в усіх рішеннях)"),
        ("h", "коди галузей права (назви й значення — масив haluzi: [код, назва, вид значення])"), ("z", "вид значення для України (meta.znachennia): 1 — міжнародний договір України прямо відсилає до практики Суду ЄС; 2 — наближення законодавства; 3 — загальні стандарти правовладдя й прав людини; 4 — лише внутрішні справи ЄС"),
        ("dp, ga", "суддя-доповідач і генеральний адвокат"), ("e", "ECLI"), ("i", "кількість рішень Суду ЄС, що посилаються на це рішення"),
        ("t", "текст: reziume — англійською й французькою лише резюме; nema — лише мовою провадження"), ("m", "fra — текст лише французькою"), ("v", "1 — опубліковано витяг"),
        ("r", "резолютивна частина мовою тексту рішення (для рішень з року meta.rezoliutyvna_z)"), ("a", "дата додавання рішення на вкладку (у рішень першого випуску поля немає)"),
    ], "meta: onovleno — дата оновлення; ostannia_data — дата найновішого рішення; arkhiv — кількість рішень архіву (dani/cj/<рік>.json, ті самі поля без r; перелік — dani/cj/index.json); dzherelo — джерело й умови"),
    ("dani/k.json", "Зарубіжна конституційна практика", "rishennia", [
        ("id", "ідентифікатор «код країни:номер рішення»"), ("court, country, court_name", "код суду, країна, назва суду"), ("date", "дата рішення"), ("published", "дата оприлюднення"),
        ("number", "номер рішення"), ("kind_uk", "вид рішення"), ("title_uk", "назва українською"), ("act_uk", "предмет перевірки (акт)"), ("result", "результат перевірки"),
        ("summary_uk", "короткий зміст"), ("operative_uk", "переклад резолютивної частини"), ("keywords_uk, kategorii, pryntsypy", "ключові слова, категорії, конституційні принципи"),
        ("url, doc_url", "сторінка й текст рішення на сайті суду"), ("lang, lang_name", "мова оригіналу"), ("official", "true — офіційне джерело"),
        ("note", "примітка"), ("added, added_run", "дата додавання"), ("words", "кількість слів короткого змісту"), ("analogichni", "схожі рішення"),
    ], "meta: updated — дата оновлення; since — з якої дати збирається; count — кількість"),
    ("dani/vc.json", "Висновки Венеційської комісії", "vysnovky", [
        ("id, ref", "номер документа (напр. CDL-AD(2026)022)"), ("seriia", "серія: CDL-AD — ухвалені Комісією висновки й доповіді; CDL-PI — публічна інформація (невідкладні висновки, збірники тощо)"),
        ("sprava", "номер справи (Opinion No.)"), ("kraina_kod, kraina", "країна"), ("date, published", "дата ухвалення чи схвалення і дата оприлюднення"),
        ("title_en, title_uk", "назва англійською й українською"), ("url_spravy, doc_url, movy", "сторінка справи, файл документа, мовні версії"),
        ("kind_uk", "вид документа"), ("adoption_uk, plenary_uk", "порядок ухвалення, пленарна сесія"), ("status", "статус (напр. схвалено пленарною сесією)"),
        ("requested_by_uk", "хто звернувся"), ("summary_uk", "короткий зміст"), ("recommendations_uk", "ключові рекомендації (список)"),
        ("kategorii, keywords_uk", "категорії й ключові слова"), ("pov_yazani", "пов'язані документи"), ("note", "примітка"), ("added, added_run", "дата додавання"),
    ], "meta: updated — дата оновлення; since — з якої дати; count — кількість"),
    ("dani/d.json", "Зарубіжна дисциплінарна практика щодо суддів", "rishennia", [
        ("id", "ідентифікатор «код джерела:номер»"), ("country, jurisdiction, body", "країна, юрисдикція, орган"), ("date, date_approx", "дата рішення; true — дата приблизна"),
        ("number", "номер"), ("kind_uk", "вид рішення"), ("judge, judge_position_uk", "суддя і посада (як у публічному рішенні; у Латвії — без імені)"),
        ("title_uk", "назва українською"), ("misconduct_uk", "суть порушення"), ("sanction, sanction_uk", "стягнення: стандартна категорія і докладно"),
        ("summary_uk", "короткий зміст"), ("keywords_uk, kategorii", "ключові слова, вид порушення"), ("url, doc_url", "сторінка й текст рішення"),
        ("lang_name", "мова оригіналу"), ("source", "джерело збору"), ("anonymized", "true — рішення знеособлене"), ("note", "примітка"), ("added, added_run", "дата додавання"),
    ], "meta: updated — дата оновлення; since — з якої дати; count — кількість"),
]


def cell(v):
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v      # щоб Excel не сприймав текст як формулу


def export_csv(T, vybir=None, nazva=None, sufiks=""):
    """CSV для Excel: людські назви колонок — як у полях сторінок текстової версії; порядок колонок — як на сторінках."""
    def norm(l):
        l = re.sub(r" \(повторний.*\)$", "", l)
        l = re.sub(r" \(#[^)]*\)$", "", l)
        return re.sub(r"^Окрема думка \d+", "Окрема думка", l)
    recs = sorted([r for r in T["recs"] if not vybir or vybir(r)], key=lambda r: (T["date"](r) or "0000", T["id"](r)), reverse=True)
    cols, rows = ["Ідентифікатор", "Дата", "Назва"], []
    for r in recs:
        row = {"Ідентифікатор": T["id"](r), "Дата": fmt(T["date"](r)) if T["date"](r) else "", "Назва": T["title"](r)}
        prev = "Назва"
        for l, v in list(T["fields"](r)) + list(T["links"](r)):
            if not v:
                continue
            l = norm(l)
            if l in ("Ідентифікатор", "Дата", "Назва"):      # дублює базову колонку (дата вже є)
                continue
            if l not in cols:
                cols.insert(cols.index(prev) + 1, l)
            prev = l
            row[l] = row[l] + " | " + str(v) if l in row else str(v)
        row["Сторінка в текстовій версії"] = T["url"](r) if T.get("url") else f"{SITE}/tekst/{T['key']}/r/{slug(T['id'](r))}.html"
        rows.append(row)
    cols.append("Сторінка в текстовій версії")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(cols)
    for row in rows:
        w.writerow([cell(row.get(c, "")) for c in cols])
    rel = f"dani/csv/{T['key']}{sufiks}.csv"
    write(rel, "\ufeff" + buf.getvalue())
    return nazva or T["name"], rel, len(rows), len(buf.getvalue().encode("utf-8"))


def polia_page(csvs):
    dl = "".join(f'<li><a href="/{E(rel)}">{E(nm)}</a> — {n} записів, {sz / 1e6:.1f} МБ</li>' for nm, rel, n, sz in csvs)
    sec = ""
    for f, name, arr, fl, meta in POLIA:
        rows = "".join(f"<dt>{E(k)}</dt><dd>{E(v)}</dd>" for k, v in fl)
        sec += (f'<h2 id="{E(f.replace("/", "-"))}">{E(name)}</h2><p class="m">Файл <a href="/{E(f)}">{SITE}/{E(f)}</a>: '
                f'записи — масив «{E(arr)}». Порожні поля можуть бути відсутні.{(" " + E(meta)) if meta else ""}</p><dl>{rows}</dl>')
    page("tekst/dani.html", "Дані: CSV для Excel і опис полів",
         "<h1>Дані: CSV для Excel і опис полів</h1>"
         "<p>Таблиці CSV відкриваються в Excel подвійним клацанням (кодування UTF-8, роздільник «;»). Колонки — ті самі поля, що на сторінках записів текстової версії; "
         "кілька значень в одній клітинці розділено « | ». Таблиці оновлюються щодня разом із текстовою версією.</p>"
         f"<h2>Таблиці CSV</h2><ul>{dl}</ul>"
         "<h2>Поля файлів JSON</h2><p>Для програмної обробки. Скорочені ключі пояснено нижче; довідники кодів — у полі meta кожного файлу.</p>" + sec,
         [("Текстова версія", "tekst/"), ("Дані: CSV і опис полів", None)], "CSV для Excel і опис полів JSON ресурсу Judex")


# ---------------- побудова ----------------
MONTHS = ["січень", "лютий", "березень", "квітень", "травень", "червень", "липень", "серпень", "вересень", "жовтень", "листопад", "грудень"]


def build_tab(T):
    base = f"tekst/{T['key']}"
    recs = sorted(T["recs"], key=lambda r: (T["date"](r) or "0000", T["id"](r)), reverse=True)
    seen = {}
    for r in recs:
        s = slug(T["id"](r))
        if s in seen:
            sys.exit(f"Збіг імен сторінок: {seen[s]} і {T['id'](r)} → {s}")
        seen[s] = T["id"](r)
    inline = T.get("inline")       # без окремих сторінок записів: повні записи — на сторінках «Усі записи за датою»
    chas = f"{base}/chas"
    if inline:
        cnt_y = Counter((T["date"](r) or "")[:4] or "bez-daty" for r in recs)
        def chas_page(r):
            d = T["date"](r) or ""
            y = d[:4] or "bez-daty"
            if len(recs) <= 150:
                return "index.html"
            return f"{y}-{d[5:7]}.html" if cnt_y[y] > 150 and y.isdigit() else f"{y}.html"
        rec_url = lambda r: f"/{chas}/{chas_page(r)}#{slug(T['id'](r))}"
    else:
        rec_url = lambda r: f"/{base}/r/{slug(T['id'](r))}.html"
    T["url"] = lambda r: SITE + rec_url(r)
    crumbs0 = [("Текстова версія", "tekst/"), (T["name"], f"{base}/")]

    def item(r):
        return f'<li><a href="{rec_url(r)}">{E(T["title"](r))}</a><br><span class="m">{fmt(T["date"](r))} · {E(T["line"](r))}</span></li>'

    def item_full(r):
        dl = "".join(f"<dt>{E(k)}</dt><dd>{E(v)}</dd>" for k, v in T.get("fields_inline", T["fields"])(r) if v)
        lk = " · ".join(f'<a href="{E(u)}">{E(t)}</a>' for t, u in T["links"](r) if u)
        rid = T["id"](r)
        return (f'<li id="{slug(rid)}"><h2>{E(T["title"](r))}</h2><p class="m">{fmt(T["date"](r))} · {E(T["line"](r))}</p><dl>{dl}'
                f'<dt>Реквізити для цитування</dt><dd>{E(T["cite"](r))}</dd></dl><p>{lk}{" · " if lk else ""}'
                f'<a href="/#{T["hash"]}?id={urllib.request.quote(rid, safe="")}">Відкрити в інтерактивному перегляді</a></p></li>')

    def ol(rs, full=False):
        return f"<ol>{''.join((item_full if full else item)(r) for r in rs)}</ol>"

    def listing(prefix, title, rs, crumbs, desc):
        """≤150 записів — одна сторінка; інакше — за роками (рік понад 150 — за місяцями). Сторінки минулих періодів не змінюються."""
        full = inline and prefix == chas
        ol_ = lambda x: ol(x, full) + (f'<p class="m">{E(T["note"])}</p>' if full else "")
        head = f"<h1>{E(title)}</h1><p class=\"m\">{len(rs)} {T['unit']}, від нових до старих.</p>"
        if len(rs) <= 150:
            page(f"{prefix}/index.html", title, head + ol_(rs), crumbs + [(title, None)], desc)
            return
        years = defaultdict(list)
        for r in rs:
            years[(T["date"](r) or "")[:4] or "bez-daty"].append(r)
        links = []
        for y in sorted(years, reverse=True):
            ry = years[y]
            if len(ry) > 150 and y.isdigit():
                months = defaultdict(list)
                for r in ry:
                    months[T["date"](r)[5:7]].append(r)
                ml = []
                for m in sorted(months, reverse=True):
                    t = f"{title} — {MONTHS[int(m) - 1]} {y}"
                    page(f"{prefix}/{y}-{m}.html", t, f"<h1>{E(t)}</h1><p class=\"m\">{len(months[m])} {T['unit']}.</p>" + ol_(months[m]),
                         crumbs + [(title, f"{prefix}/"), (f"{y}", f"{prefix}/{y}.html"), (MONTHS[int(m) - 1], None)], f"{desc}, {MONTHS[int(m) - 1]} {y}")
                    ml.append(f'<li><a href="/{prefix}/{y}-{m}.html">{MONTHS[int(m) - 1]} {y}</a> — {len(months[m])}</li>')
                page(f"{prefix}/{y}.html", f"{title} — {y}", f"<h1>{E(title)} — {y}</h1><p class=\"m\">{len(ry)} {T['unit']}, за місяцями.</p><ul>{''.join(ml)}</ul>",
                     crumbs + [(title, f"{prefix}/"), (y, None)], f"{desc}, {y}")
            else:
                page(f"{prefix}/{y}.html", f"{title} — {y}", f"<h1>{E(title)} — {y}</h1><p class=\"m\">{len(ry)} {T['unit']}.</p>" + ol_(ry),
                     crumbs + [(title, f"{prefix}/"), (y, None)], f"{desc}, {y}")
            links.append(f'<li><a href="/{prefix}/{y}.html">{"без дати" if y == "bez-daty" else E(y)}</a> — {len(ry)}</li>')
        page(f"{prefix}/index.html", title, head + f"<ul>{''.join(links)}</ul>", crumbs + [(title, None)], desc)

    # окремі сторінки записів
    for r in ([] if inline else recs):
        dl = "".join(f"<dt>{E(k)}</dt><dd>{E(v)}</dd>" for k, v in T["fields"](r) if v)
        lk = "".join(f'<li><a href="{E(u)}">{E(t)}</a></li>' for t, u in T["links"](r) if u)
        rid = T["id"](r)
        page(rec_url(r)[1:], T["title"](r),
             f"<h1>{E(T['title'](r))}</h1><p class=\"m\">{E(T['name'])} · {fmt(T['date'](r))}</p><dl>{dl}</dl>"
             f"<h2>Реквізити для цитування</h2><p>{E(T['cite'](r))}</p><h2>Посилання</h2><ul>{lk}"
             f'<li><a href="/#{T["hash"]}?id={urllib.request.quote(rid, safe="")}">Відкрити в інтерактивному перегляді</a></li></ul><p class="m">{E(T["note"])}</p>',
             crumbs0 + [(T["title"](r)[:80], None)], (T["line"](r) + ". " + T["title"](r))[:300])
    # показчики
    listing(chas, "Усі записи за датою", recs, crumbs0, f"{T['name']}: усі записи від нових до старих")
    fac_html = []
    for fk, fl, get in T["facets"]:
        groups = defaultdict(list)
        for r in recs:
            for v in get(r):
                if v: groups[v].append(r)
        lines = []
        for v in sorted(groups, key=lambda v: (-len(groups[v]), v)):
            pref = f"{base}/{fk}/{vslug(v)}"
            listing(pref, f"{fl}: {v}", groups[v], crumbs0 + [(fl, f"{base}/#{fk}")], f"{T['name']} — {fl}: {v}")
            lines.append(f'<li><a href="/{pref}/">{E(v)}</a> — {len(groups[v])}</li>')
        fac_html.append(f'<h2 id="{fk}">{E(fl)}</h2><ul>{"".join(lines)}</ul>')
    page(f"{base}/index.html", T["name"],
         f"<h1>{E(T['name'])}</h1><p>{E(T['about'])}</p><p class=\"m\">Записів: {len(recs)}. Дані оновлено: {fmt(T['updated'])}; оновлюються {E(T['freq'])}.</p>"
         f'<p><a href="/{base}/chas/">Усі записи за датою (за роками й місяцями)</a> · <a href="/#{T["hash"]}">Інтерактивна вкладка</a></p>{"".join(fac_html)}',
         [("Текстова версія", "tekst/"), (T["name"], None)], T["about"])
    return len(recs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dzherela", help="тека з k.json, d.json, vs.json, vk.json (для перевірки без мережі)")
    a = ap.parse_args()
    raw = {k: get(a.dzherela, k) for k in KEYS}
    for k, n in (("k", "rishennia"), ("d", "rishennia"), ("vs", "p"), ("vk", "p")):
        if not raw[k].get(n):
            sys.exit(f"Порожні дані «{k}» — нічого не змінюю")
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    for k in KEYS:                 # службові відомості джерел (адреси репозиторіїв) у копію не переносити
        (raw[k].get("meta") or {}).pop("repo", None)
    for k in ("k", "d", "vs"):
        write(f"dani/{k}.json", dump(raw[k]))
    for k in OPT:                  # необов'язкове джерело недоступне — лишається попередня копія на сайті
        x = get(a.dzherela, k, opt=True)
        prev = os.path.join(ROOT, "dani", f"{k}.json")
        if x is not None:
            m = x.get("meta", {})
            print(f"Джерело «{k}»: завантажено ({m.get('count', m.get('rishen', '?'))} записів, оновлено {m.get('updated', m.get('onovleno', '?'))})")
        elif not a.dzherela and not json.loads(os.environ.get("DZHERELA") or "{}").get(k):
            print(f"Джерело «{k}»: адреси немає в секреті DZHERELA — лишаю попередню копію")
        else:
            print(f"Джерело «{k}»: не завантажено — лишаю попередню копію")
        if x is None and os.path.exists(prev):
            x = json.load(open(prev, encoding="utf-8"))
            if k == "cj":          # архів попередніх років — окремими файлами
                x["rishennia"] = x.get("rishennia", []) + cj_arkhiv()
        if x is not None:
            (x.get("meta") or {}).pop("repo", None)
            if k == "cj":
                zapysaty_cj(x, dump)
            else:
                write(f"dani/{k}.json", dump(x))
        raw[k] = x
    roky = defaultdict(list)       # колегії ВС — за роками рішення, щоб щотижня змінювався лише поточний рік
    for x in raw["vk"]["p"]:
        roky[(x.get("d") or "")[:4] or "bez-daty"].append(x)
    for y, lst in roky.items():
        write(f"dani/vk/{y}.json", dump({"p": lst}))
    write("dani/vk/index.json", dump({"roky": sorted(roky, reverse=True), "kilkist": {y: len(v) for y, v in roky.items()}}))
    dj_p = os.path.join(ROOT, "vpvs", "dajdzhest.json")      # нові постанови ВП ВС — дані лежать на самому сайті
    dj_vs = json.load(open(dj_p, encoding="utf-8")) if os.path.exists(dj_p) else None
    tabs = [tab_k(raw["k"])] + ([tab_vc(raw["vc"])] if raw.get("vc") and raw["vc"].get("vysnovky") else []) + [tab_d(raw["d"])] \
        + ([tab_cj(raw["cj"])] if raw.get("cj") and raw["cj"].get("rishennia") else []) + [tab_vs(raw["vs"], raw["vk"], dj_vs)]
    ua_path = os.path.join(ROOT, "ua", "dani.json")       # українська вкладка — дані лежать на самому сайті
    if os.path.exists(ua_path):
        tabs.append(tab_ua(json.load(open(ua_path, encoding="utf-8"))))
    counts = {T["key"]: build_tab(T) for T in tabs}
    csvs = []
    for T in tabs:
        if T["key"] == "vs":         # колегії суддів — окремою таблицею, бо їх у кілька разів більше
            csvs.append(export_csv(T, lambda x: x["r"] != 5, "Практика Верховного Суду: зразкові справи, Велика Палата, об'єднані палати, палати, нові постанови ВП ВС"))
            csvs.append(export_csv(T, lambda x: x["r"] == 5, "Практика Верховного Суду: колегії суддів (автоматична розмітка)", "-kolehii"))
        else:
            csvs.append(export_csv(T))
    polia_page(csvs)
    secs = "".join(f'<li><a href="/tekst/{T["key"]}/">{E(T["name"])}</a> — {counts[T["key"]]} {T["unit"]}; дані оновлено {fmt(T["updated"])}, оновлюються {E(T["freq"])}.<br><span class="m">{E(T["about"])}</span></li>' for T in tabs)
    page("tekst/index.html", "Текстова версія",
         f"<h1>Judex — текстова версія</h1><p>Та сама практика, що й на інтерактивній сторінці, у вигляді звичайних сторінок: для ШІ-помічників, пошукових систем і читачів без JavaScript.</p><ul>{secs}"
         "</ul><p><a href=\"/tekst/dani.html\">Дані: таблиці CSV для Excel і опис полів JSON</a></p>",
         [("Текстова версія", None)], "Judex — текстова версія практики")
    # llms.txt
    L = ["# Judex", "",
         "> Зарубіжна конституційна практика, висновки Венеційської комісії, зарубіжна дисциплінарна практика щодо суддів, практика Суду ЄС і Загального суду ЄС, практика Верховного Суду України (lpd.court.gov.ua) та українська дисциплінарна практика щодо суддів. Укладач (автор ресурсу): В'ячеслав Плескач.", "",
         "Як шукати: відкрийте показчик потрібного розділу, оберіть рік, суд, категорію, галузь чи стягнення й переходьте за посиланнями до сторінок записів. "
         "На сторінці запису — повний короткий зміст, реквізити для цитування і посилання на офіційне джерело (сайт суду чи Венеційської комісії, ЄДРСР, lpd.court.gov.ua, EUR-Lex). "
         "У розділі практики Суду ЄС окремих сторінок записів немає: повні записи — на сторінках «Усі записи за датою» (за роками й місяцями), показчики посилаються на них. "
         "Посилайтеся на офіційне джерело, а не на цей ресурс; короткі змісти зарубіжних рішень — неофіційний переклад.", ""]
    for T in tabs:
        L += [f"## {T['name']}", "", f"{T['about']} Записів: {counts[T['key']]}. Дані оновлено {fmt(T['updated'])}; оновлюються {T['freq']}.", "",
              f"- [Показчик розділу]({SITE}/tekst/{T['key']}/): за {', '.join(fl.lower() for _, fl, _ in T['facets'])}",
              f"- [Усі записи за датою]({SITE}/tekst/{T['key']}/chas/): за роками й місяцями", ""]
    L += ["## Дані у форматі JSON (для програмної обробки)", "",
          f"- {SITE}/dani/k.json — зарубіжна конституційна практика", f"- {SITE}/dani/vc.json — висновки Венеційської комісії", f"- {SITE}/dani/d.json — зарубіжна дисциплінарна практика",
          f"- {SITE}/dani/cj.json — практика Суду ЄС і Загального суду ЄС з 2020 року", f"- {SITE}/dani/cj/index.json — практика Суду ЄС, архів попередніх років (файли за роками)",
          f"- {SITE}/dani/vs.json — практика ВС (зразкові справи, ВП, ОП, палати)", f"- {SITE}/dani/vk/index.json — практика ВС, колегії суддів (файли за роками)", f"- {SITE}/ua/dani.json — українська дисциплінарна практика щодо суддів",
          f"- {SITE}/vpvs/dajdzhest.json — нові постанови Великої Палати ВС", "",
          f"Опис полів (скорочені ключі, коди, можливі значення): {SITE}/tekst/dani.html", "",
          "## Таблиці CSV для Excel", "", "UTF-8 з BOM, роздільник «;», колонки — поля сторінок записів текстової версії.", ""] + \
         [f"- {SITE}/{rel} — {nm} ({n} записів)" for nm, rel, n, _ in csvs] + ["",
          "## Інтерактивна сторінка", "", f"- {SITE}/ — пошук і фільтри (потребує JavaScript)", ""]
    write("llms.txt", "\n".join(L))
    write("tekst/s.css", CSS + "\n")
    # видалити застарілі сторінки tekst/
    removed = 0
    for dp, dn, fn in [*os.walk(OUT), *os.walk(os.path.join(ROOT, "dani"))]:
        for f in fn:
            p = os.path.normpath(os.path.join(dp, f))
            if p not in WRITTEN:
                os.remove(p); removed += 1
    # sitemap і robots
    urls = [f"{SITE}/", f"{SITE}/llms.txt"] + sorted(f"{SITE}/" + os.path.relpath(p, ROOT).replace(os.sep, "/") for p in WRITTEN if p.endswith(".html"))
    if len(urls) > 50000:
        sys.exit("Понад 50 000 адрес — розбийте sitemap")
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"<url><loc>{E(u)}</loc></url>\n" for u in urls) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    print(f"записів: {counts}; сторінок: {len([p for p in WRITTEN if p.endswith('.html')])}; змінено файлів: {CHANGED}; видалено: {removed}")


if __name__ == "__main__":
    main()

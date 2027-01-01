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

З 20.12.2026 (аудит Judex, раунд 5): погодження в meta.vylucheno і meta.vypravleno — лише рядок «власник: погоджено
ДД.ММ.РРРР [(примітка)]»; порожнє чи false — не погоджено, інше — неоднозначне (відхиляється); meta.vypravleno звіряється з
полем (pole), старим (bulo) і новим (stalo) значеннями; meta.vylucheno не може називати чинний запис; --test-bez-publikatsii —
непогоджене лише попередження, а зібране не переноситься у файли сайту.
З 20.12.2026 (гілка audyt-2-p1; аудит Judex, другий раунд, § 2): збірка йде в тимчасову теку, і файли сайту замінюються лише
після всіх перевірок — інакше попередній опублікований стан лишається повністю. Перевірки джерел: не порожні, id унікальні,
жоден запис не зник без переліку meta.vylucheno в самому джерелі, жоден рік, що був, не зник; необов'язкове джерело (vc, cj),
порожнє чи недоступне, — лишається попередня копія, а стан і вік останньої доброї копії — у dani/stan.json. Токен DZHERELA_TOKEN
надсилається лише хостам із DZHERELA_TOKEN_HOSTY (типово — хости GitHub) і знімається при переспрямуванні на інший хост.
Одночасний запуск у тій самій теці — помилка (блокування). Старі адреси українських записів (ua/perenapravlennia.json) —
статичні сторінки-перенаправлення tekst/ua/r/<стара адреса>.html.

  DZHERELA='{"k":"https://…",…}' python3 tools/tekst.py
  python3 tools/tekst.py --dzherela <тека з k.json d.json vs.json vk.json [vc.json] [cj.json або cj.json.gz]>   (перевірка без мережі)
"""
import argparse, csv, fcntl, gzip, hashlib, html, http.client, io, json, os, re, shutil, ssl, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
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


# Повторні спроби завантаження джерела (№ 458, 26.12.2026): разова помилка мережі не має зупиняти випуск.
PAUZY = (10, 30)              # секунди перед другою і третьою спробою
MEZHA_SPROB = 300             # якщо на джерело вже пішло стільки секунд — більше не повторювати (межа часу процесу — 20–30 хв)
TYMCHASOVI = {408, 429, 500, 502, 503, 504}


def tymchasova(e):
    """Чи варто повторити: тимчасові відповіді сервера й обрив з'єднання. 401, 403, 404, заборонене переспрямування,
    хибний сертифікат і зіпсований зміст повтор не виправить."""
    if isinstance(e, urllib.error.HTTPError):
        return e.code in TYMCHASOVI
    if isinstance(e, urllib.error.URLError):
        return not isinstance(e.reason, ssl.SSLCertVerificationError)
    return isinstance(e, (ConnectionError, TimeoutError, http.client.IncompleteRead, http.client.RemoteDisconnected))


def opys_pomylky(e):
    """Вид помилки й код — без адреси джерела: журнал автоматизації публічний."""
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTPError {e.code}"
    if isinstance(e, urllib.error.URLError) and isinstance(e.reason, BaseException):
        return f"URLError ({type(e.reason).__name__})"
    return type(e).__name__


def zavantazhyty(req, key):
    pochatok = time.monotonic()
    for n in range(len(PAUZY) + 1):
        try:
            with OPENER.open(req, timeout=300) as r:
                return r.read()
        except Exception as e:
            if n == len(PAUZY) or not tymchasova(e) or time.monotonic() - pochatok > MEZHA_SPROB:
                raise
            print(f"::warning::Джерело «{key}»: {opys_pomylky(e)}, спроба {n + 1} з {len(PAUZY) + 1} — повтор через {PAUZY[n]} с", flush=True)
            time.sleep(PAUZY[n])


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
    if os.environ.get("DZHERELA_TOKEN") and dozvolena_adresa_tokena(urls[key]):
        hdr["Authorization"] = "Bearer " + os.environ["DZHERELA_TOKEN"]   # токен лише на читання, лише HTTPS і лише своїм хостам
    req = urllib.request.Request(urls[key], headers=hdr)
    try:
        return json.loads(rozpakuvaty(zavantazhyty(req, key)).decode("utf-8"))
    except Exception as e:     # без адреси джерела в повідомленні: журнал автоматизації публічний
        if opt:
            print(f"::warning::Не вдалося завантажити дані «{key}»: {opys_pomylky(e)} — лишаю попередню копію")
            return None
        sys.exit(f"Не вдалося завантажити дані «{key}»: {opys_pomylky(e)}")


def token_hosty():
    h = os.environ.get("DZHERELA_TOKEN_HOSTY") or "raw.githubusercontent.com,api.github.com,github.com,objects.githubusercontent.com"
    return {x.strip().lower() for x in h.split(",") if x.strip()}


def dozvolena_adresa_tokena(url):
    """Токен — лише для адрес HTTPS на затверджених хостах (DZHERELA_TOKEN_HOSTY) і лише для читання даних джерел (GET)."""
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and (u.hostname or "").lower() in token_hosty()


class BezTokenaNaInshyiKhost(urllib.request.HTTPRedirectHandler):
    """Переспрямування на інший хост — без заголовка Authorization (urllib типово переносить його);
    з HTTPS на HTTP — заборонено (зниження захисту), з 20.12.2026 (раунд 3)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(req.full_url).scheme == "https" and urllib.parse.urlsplit(newurl).scheme != "https":
            raise urllib.error.HTTPError(req.full_url, code, "переспрямування з HTTPS на незахищену адресу заборонено", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname:
            for k in list(new.headers):
                if k.lower() == "authorization":
                    del new.headers[k]
            new.unredirected_hdrs.pop("Authorization", None)
        return new


OPENER = urllib.request.build_opener(BezTokenaNaInshyiKhost)


# ---------------- запис файлів ----------------
# Файли пишуться в тимчасову теку STAGE; у ROOT вони потрапляють лише в zaminyty() після всіх перевірок.
WRITTEN = set()          # шляхи в ROOT (нормалізовані), які має містити новий стан
CHANGED = 0
STAGE = None


def write(rel, text):
    global CHANGED
    p = os.path.join(ROOT, rel)
    WRITTEN.add(os.path.normpath(p))
    q = os.path.join(STAGE, rel)
    os.makedirs(os.path.dirname(q), exist_ok=True)
    with open(q, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            if f.read() == text:
                return
    CHANGED += 1


def zaminyty():
    """Перенести зібране з STAGE у ROOT: змінені файли — заміною (os.replace), застарілі в dani/ і tekst/ — видалити.
    З 20.12.2026 (раунд 3): перед першою зміною — резервна копія кожного файла, що змінюється чи видаляється; будь-яка
    помилка посеред заміни (диск, права, переривання) відновлює весь попередній стан, і лише тоді помилка йде далі.
    Пофайлова заміна не атомарна для теки в цілому: від аварійного вимкнення машини захищає окремий коміт у робочому процесі."""
    zminy = []
    for p in sorted(WRITTEN):
        q = os.path.join(STAGE, os.path.relpath(p, ROOT))
        if not (os.path.exists(p) and open(p, "rb").read() == open(q, "rb").read()):
            zminy.append(("замінити", p, q))
    for dp, dn, fn in [*os.walk(OUT), *os.walk(os.path.join(ROOT, "dani"))]:
        for f in fn:
            p = os.path.normpath(os.path.join(dp, f))
            if p not in WRITTEN:
                zminy.append(("видалити", p, None))
    rez = tempfile.mkdtemp(prefix="judex-rezerv-")
    zroblene = []
    zbii_pislia = int(os.environ.get("JUDEX_TEST_ZBII_ZAMINY") or 0)   # лише для тестів: штучна помилка після N замін
    try:
        for n, (dia, p, q) in enumerate(zminy, 1):
            kopiia = os.path.join(rez, os.path.relpath(p, ROOT)) if os.path.exists(p) else None
            if kopiia:
                os.makedirs(os.path.dirname(kopiia), exist_ok=True)
                shutil.copy2(p, kopiia)
            zroblene.append((p, kopiia))
            if dia == "замінити":
                os.makedirs(os.path.dirname(p), exist_ok=True)
                shutil.copyfile(q, p + ".novyi")
                os.replace(p + ".novyi", p)
            else:
                os.remove(p)
            if zbii_pislia and n >= zbii_pislia:
                raise OSError("штучна помилка заміни (JUDEX_TEST_ZBII_ZAMINY)")
    except BaseException:
        for p, kopiia in reversed(zroblene):
            if kopiia:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                shutil.copy2(kopiia, p)
            elif os.path.exists(p):
                os.remove(p)
            if os.path.exists(p + ".novyi"):
                os.remove(p + ".novyi")
        shutil.rmtree(rez, ignore_errors=True)
        raise
    shutil.rmtree(rez, ignore_errors=True)
    return sum(1 for d, _, _ in zminy if d == "видалити")


# ---------------- персональні дані в сформованих файлах ----------------
_U, _L = "А-ЯІЇЄҐ", "а-яіїєґ'’ʼ"
PD_RX = (
    ("суддя Прізвище І.Б.", re.compile(rf"\bсудд\w*\s+(?:[{_U}][{_L}]+\s+){{0,6}}?(?P<s>[{_U}][{_L}]{{2,}}(?:-[{_U}][{_L}]+)?)\s+[{_U}]\.\s?[{_U}]\.(?!\s?[{_U}]\.)")),
    ("суддя І.Б. Прізвище", re.compile(rf"\bсудд\w*\s+(?:[{_U}][{_L}]+\s+){{0,6}}?[{_U}]\.\s?[{_U}]\.\s?(?P<s>[{_U}][{_L}]{{2,}})")),
    ("Прізвище Ім'я По батькові", re.compile(rf"(?<![{_U}{_L}])(?P<s>[{_U}][{_L}]+)\s+[{_U}][{_L}]+\s+[{_U}][{_L}]+(?:ович|евич|йович|івна|ївна|овна|евна)\b")),
)
PD_INSTYT = re.compile(r"(?i)суд|рад|палат|област|район|міськ|окруж|апеляц|верхов|київ|харків|одес|львів|дніпр|велик")


def pd_u_vyhodi():
    """Сформовані файли української вкладки (сторінки tekst/ua/, CSV, сторінки перенаправлень, ua/dani.json):
    шаблони імен суддів поза знеособленою формою; діагностика — файл і тип збігу, без фрагмента (раунд 3)."""
    out = []
    for p in sorted(WRITTEN):
        rel = os.path.relpath(p, ROOT)
        if not (rel.startswith(os.path.join("tekst", "ua")) or ("ua" in os.path.basename(rel) and rel.startswith(os.path.join("dani", "csv")))):
            continue
        t = html.unescape(re.sub(r"<[^>]+>", " ", open(os.path.join(STAGE, rel), encoding="utf-8").read()))
        for typ, rx in PD_RX:
            if any(not PD_INSTYT.search(m["s"]) for m in rx.finditer(t)):
                out.append(f"{rel}: {typ}")
    return out


# ---------------- перевірка джерел ----------------
ID_POLE = {"k": ("rishennia", "id"), "d": ("rishennia", "id"), "vs": ("p", "i"), "vk": ("p", "i"),
           "vc": ("vysnovky", "id"), "cj": ("rishennia", "id")}


class PoperedniaKopiia(Exception):
    """Попередня копія на сайті пошкоджена чи неповна — з нею не можна порівняти нові дані."""


def chytaty_json(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PoperedniaKopiia(f"{os.path.relpath(p, ROOT)}: {type(e).__name__}") from None


def roky_z_indeksu(teka):
    """Річні файли за index.json; рік з індексу без файла — помилка (з 20.12.2026: раніше мовчки пропускався)."""
    ix = os.path.join(ROOT, "dani", teka, "index.json")
    if not os.path.exists(ix):
        return None
    out = []
    for y in chytaty_json(ix).get("roky", []):
        f = os.path.join(ROOT, "dani", teka, f"{y}.json")
        if not os.path.exists(f):
            raise PoperedniaKopiia(f"dani/{teka}/{y}.json є в індексі, але файла немає")
        out += chytaty_json(f).get("p", [])
    return out


def poperednia_kopiia(k):
    p = os.path.join(ROOT, "dani", f"{k}.json")
    if k == "vk":
        roky = roky_z_indeksu("vk")
        return None if roky is None else {"p": roky}
    if not os.path.exists(p):
        return None
    x = chytaty_json(p)
    if k == "cj":
        x["rishennia"] = x.get("rishennia", []) + (roky_z_indeksu("cj") or [])
    return x


NEZMINNI = {"k": ("date", "number"), "d": ("date",), "vs": ("d",), "vk": ("d",), "vc": ("date",), "cj": ("d",)}


# Формат погодження (з 20.12.2026, аудит Judex, раунд 5): лише рядок «власник: погоджено ДД.ММ.РРРР» з необов'язковою
# приміткою в дужках. Порожнє, false, null — не погоджено; будь-яке інше значення («ні», «так», true, пробіли з текстом,
# дата без «власник: погоджено») — неоднозначне й відхиляється завжди, зокрема в тестовому режимі.
R_POHODZHENO = re.compile(r"^власник: погоджено (\d{2})\.(\d{2})\.(\d{4})(?: \([^()]+\))?$")
TEST_BEZ_PUBLIKATSII = False      # --test-bez-publikatsii: непогоджене — попередження, файли сайту не замінюються
POPEREDZHENNIA = []


def stan_pohodzhennia(v):
    """→ «так», «ні» або «неоднозначно»."""
    if v is None or v is False or (isinstance(v, str) and not v.strip()):
        return "ні"
    if isinstance(v, str):
        m = R_POHODZHENO.match(v.strip())
        if m:
            import datetime as dt
            try:
                dt.date(int(m[3]), int(m[2]), int(m[1]))
                return "так"
            except ValueError:
                pass
    return "неоднозначно"


def perelik_pohodzhen(x, kliuch, p, k):
    """meta.vylucheno / meta.vypravleno — масив об'єктів {id, prychyna, pohodzheno[, pole, bulo, stalo]} з унікальними id
    (з 20.12.2026, раунд 3; формат погодження — раунд 5): рядок, список рядків, запис без причини — помилка; неоднозначне
    погодження — помилка завжди; непогоджене — помилка, а в тестовому режимі — попередження (публікацію заблоковано).
    Для vypravleno обов'язкові pole (незмінний реквізит схеми джерела), bulo і stalo — дозвіл звіряється з ними."""
    v = (x.get("meta") or {}).get(kliuch)
    if v in (None, []):
        return {}
    if not isinstance(v, list) or not all(isinstance(q, dict) for q in v):
        p.append(f"«{k}»: meta.{kliuch} має бути масивом об'єктів {{id, prychyna, pohodzheno}}")
        return {}
    ids = [str(q.get("id") or "") for q in v]
    if "" in ids or len(set(ids)) != len(ids):
        p.append(f"«{k}»: meta.{kliuch} — порожній чи повторений id")
    stany = {i: stan_pohodzhennia(q.get("pohodzheno")) for i, q in zip(ids, v)}
    bez_prychyny = [i for i, q in zip(ids, v) if not str(q.get("prychyna") or "").strip()]
    if bez_prychyny:
        p.append(f"«{k}»: meta.{kliuch} без причини — {bez_prychyny[:5]}")
    neodn = [i for i, s in stany.items() if s == "неоднозначно"]
    if neodn:
        p.append(f"«{k}»: meta.{kliuch} — неоднозначне погодження (допустимо лише «власник: погоджено ДД.ММ.РРРР») — {neodn[:5]}")
    ni = [i for i, s in stany.items() if s == "ні"]
    if ni:
        (POPEREDZHENNIA if TEST_BEZ_PUBLIKATSII else p).append(
            f"«{k}»: meta.{kliuch} без погодження — {ni[:5]}" + (" (тестовий режим; публікацію заблоковано)" if TEST_BEZ_PUBLIKATSII else ""))
    if kliuch == "vypravleno":
        nepovni = [i for i, q in zip(ids, v) if q.get("pole") not in NEZMINNI[k] or "bulo" not in q or "stalo" not in q]
        if nepovni:
            p.append(f"«{k}»: meta.vypravleno — потрібні pole (одне з {list(NEZMINNI[k])}), bulo і stalo — {nepovni[:5]}")
    dozv = {"так"} | ({"ні"} if TEST_BEZ_PUBLIKATSII else set())
    return {i: q for i, q in zip(ids, v) if str(q.get("prychyna") or "").strip() and stany[i] in dozv}


def zmina_osnovnoho(r0, r1):
    """«Практика ВС» (vs, vk): d і ms — дата й номер НАЙНОВІШОГО рішення позиції, тож нове рішення в базі ВС законно змінює
    d того самого id (з 01.01.2027: через це зупинилися випуски 29 і 31.12.2026). Це заміна, а не правка дати, лише коли
    нова пара (номер, дата) є серед рішень позиції (ds), нова дата не давніша, а колишнє рішення нікуди не зникло й дати
    не змінило; якщо колись рішень не було зовсім — досить першого. Усе інше, як і раніше, потребує meta.vypravleno."""
    para = lambda r: (str(r.get("ms") or ""), str(r.get("d") or ""))
    sklad = lambda r: {(str(x[0] or ""), str(x[1] or "")) for x in r.get("ds") or [] if isinstance(x, list) and len(x) > 1}
    nova, stara, ye = para(r1), para(r0), sklad(r1)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", nova[1]) or nova not in ye:
        return False
    if not stara[1]:
        return not sklad(r0)
    return nova != stara and nova[1] >= stara[1] and stara in ye


def perelik_prychyn(problemy):
    """Кожна причина — окремим рядком «  – …» (з 01.01.2027, № 577): pages_vorota.py передає їх у журнал усі й повністю."""
    return f"причин — {len(problemy)}" + "".join("\n  – " + re.sub(r"\s+", " ", x) for x in problemy)


def perevirka_dzherela(k, x, stare):
    """Причини відмовитися від нових даних джерела k (порожній список — гаразд)."""
    arr, pole = ID_POLE[k]
    recs = (x or {}).get(arr) or []
    if not recs:
        return [f"порожні дані «{k}»"]
    p = []
    ids = [str(r.get(pole) or r.get("id") or "") for r in recs]
    if "" in ids:
        p.append(f"«{k}»: запис без id")
    dubli = [i for i, n in Counter(ids).items() if n > 1 and i]
    if dubli:
        p.append(f"«{k}»: повтор id {dubli[:5]}")
    if stare:
        sids = {str(r.get(pole) or r.get("id") or "") for r in stare.get(arr) or []}
        dozv = perelik_pohodzhen(x, "vylucheno", p, k)
        vypr = perelik_pohodzhen(x, "vypravleno", p, k)
        nove = {str(r.get(pole) or r.get("id") or ""): r for r in recs}
        for r0 in stare.get(arr) or []:          # незмінні реквізити за схемою джерела: дата (й номер) того самого id
            i = str(r0.get(pole) or r0.get("id") or "")
            r1 = nove.get(i)
            if r1 is None:
                continue
            zm = [pp for pp in NEZMINNI[k] if (r0.get(pp) or "") != (r1.get(pp) or "")]
            q = vypr.get(i)
            if q:                                # з раунду 5: дозвіл — на конкретне поле, старе й нове значення
                inshi = [pp for pp in zm if pp != q.get("pole")]
                if inshi:
                    p.append(f"«{k}»: змінено незмінний реквізит {inshi} запису {i} поза дозволом meta.vypravleno (поле {q.get('pole')})")
                pp = q.get("pole")
                if pp in zm and (str(r0.get(pp) or "") != str(q.get("bulo") or "") or str(r1.get(pp) or "") != str(q.get("stalo") or "")):
                    p.append(f"«{k}»: meta.vypravleno запису {i} не відповідає зміні поля {pp} (старе чи нове значення інше)")
                continue
            if zm and not (k in ("vs", "vk") and zmina_osnovnoho(r0, r1)):
                p.append(f"«{k}»: змінено незмінний реквізит {zm} запису {i} без meta.vypravleno")
        protyrichchia = sorted(i for i in dozv if i in nove)
        if protyrichchia:
            p.append(f"«{k}»: meta.vylucheno називає чинні записи — {protyrichchia[:5]}")
        per = (x.get("meta") or {}).get("perenapravlennia") or {}   # раунд 3: змінений id з перенаправленням на чинний запис — не втрата
        if not isinstance(per, dict):
            p.append(f"«{k}»: meta.perenapravlennia — не об'єкт «старий id → новий id»")
            per = {}
        bez_tsili = sorted(st for st, nv in per.items() if str(nv) not in set(ids))
        if bez_tsili:
            p.append(f"«{k}»: перенаправлення на відсутній запис — {len(bez_tsili)}, напр. {bez_tsili[:5]}")
        znyk = sorted(sids - set(ids) - set(dozv) - set(per) - {""})
        if znyk:
            p.append(f"«{k}»: зникли записи без meta.vylucheno — {len(znyk)}, напр. {znyk[:5]}")
        rik = lambda r: str(r.get("d") or r.get("date") or "")[:4]
        roky_buly = {rik(r) for r in stare.get(arr) or []} - {""}
        roky_ie = {rik(r) for r in recs}
        if roky_buly - roky_ie:
            p.append(f"«{k}»: зникли роки {sorted(roky_buly - roky_ie)}")
    return p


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
            ("Ключові слова", " · ".join(r.get("keywords_uk") or [])),
            ("Рубрики тезауруса CODICES", " · ".join(dict.fromkeys(f"{k} {n}" for c in r.get("codices") or [] for k, n in c.get("rub") or []))),
            ("Примітка", r.get("note")),
        ]
    return dict(
        key="k", hash="konstytutsiina", name="Зарубіжна конституційна практика", unit="рішень",
        about="Рішення конституційних судів 22 держав по суті щодо конституційності законів, підзаконних актів і міжнародних договорів (з 01.06.2026); короткий зміст і переклад резолютивної частини українською.",
        freq="щотижня, у понеділок", updated=meta.get("updated", ""),
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("date", ""), title=lambda r: r.get("title_uk", ""),
        line=lambda r: f"{r.get('country','')}, {r.get('number','')} — {r.get('result','')}",
        facets=[("sud", "Суд (держава)", lambda r: [r.get("country", "")]),
                ("kategoriia", "Категорія", lambda r: r.get("kategorii") or []),
                ("pryntsyp", "Принцип", lambda r: r.get("pryntsypy") or []),
                ("rezultat", "Результат", lambda r: [r.get("result", "")])],
        fields=fields,
        links=lambda r: [("Сторінка рішення на сайті суду", r.get("url")), ("Текст рішення (оригінал)", r.get("doc_url") if r.get("doc_url") != r.get("url") else None)]
                        + [(f"Précis CODICES {c.get('kod', '')}", c.get("url")) for c in r.get("codices") or []],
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
        freq="щотижня, у понеділок (нові документи — переважно після пленарних сесій у березні, червні, жовтні й грудні)", updated=meta.get("updated", ""),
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
        freq="щомісяця, у понеділок після 6-го числа", updated=meta.get("updated", ""),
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


def cj_oryhinaly(rishennia):
    """Повернути в записи з українським перекладом (ru) резолютивну частину мовою оригіналу з dani/cj/oryhinal/<рік>.json."""
    kesh = {}
    for r in rishennia:
        if r.get("ru") and not r.get("r"):
            y = (r.get("d") or "")[:4]
            if y not in kesh:
                f = os.path.join(ROOT, "dani", "cj", "oryhinal", f"{y}.json")
                kesh[y] = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
            if kesh[y].get(r["id"]):
                r["r"] = kesh[y][r["id"]]
    return rishennia


def zapysaty_cj(x, dump):
    """Суд ЄС: dani/cj.json — рішення з року meta.rezoliutyvna_z (вантажиться одразу); старіші — dani/cj/<рік>.json (кнопка «+ Архів»)."""
    meta = dict(x.get("meta") or {})
    z = str(meta.get("rezoliutyvna_z") or "2020")
    osn, orh = [], defaultdict(dict)      # оригінал перекладених резолютивних частин — окремо за роками (вантажиться кнопкою в картці)
    for r in x["rishennia"]:
        if (r.get("d") or "") >= z:
            if r.get("ru") and r.get("r"):
                orh[r["d"][:4]][r["id"]] = r["r"]
                r = {k: v for k, v in r.items() if k != "r"}
            osn.append(r)
    for y, lst in orh.items():
        write(f"dani/cj/oryhinal/{y}.json", dump(lst))
    roky = defaultdict(list)
    for r in x["rishennia"]:
        if (r.get("d") or "") < z:
            roky[(r.get("d") or "")[:4] or "bez-daty"].append({k: v for k, v in r.items() if k not in ("r", "ru")})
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
    sud = lambda r: "Загальний суд" if r.get("u") == "T" else "Суд справедливості"
    sud_r = lambda r: "Загального суду ЄС" if r.get("u") == "T" else "Суду справедливості ЄС"
    nazva = lambda r: r.get("nu") or r.get("n")
    spravy = lambda r: r.get("ss") or [r.get("s", "")]
    stan = {"reziume": "англійською і французькою опубліковано лише резюме", "nema": "тексту англійською чи французькою немає (лише мовою провадження)"}

    def fields(r):
        return [
            ("Суд", sud(r)), ("Склад суду", r.get("k")),
            ("Номер справи", ", ".join(spravy(r))), ("Вид провадження", "; ".join(r.get("p") or [])),
            ("Держава", ", ".join(dz.get(g, g) for g in r.get("g") or [])), ("Сторони", nazva(r)), ("Сторони (мовою оригіналу)", r.get("n") if r.get("nu") else None),
            ("Суд, що звернувся", r.get("zs")), ("Ключові слова (неофіційний переклад)", r.get("wu")), ("Ключові слова (мовою оригіналу)", r.get("w")), ("Галузі права", " · ".join(hn.get(h, h) for h in r.get("h") or [])),
            ("Значення для України", " · ".join(f"{z} — {zn.get(z, z)}" for z in r.get("z") or [])),
            ("Суддя-доповідач", r.get("dp")), ("Генеральний адвокат", r.get("ga")), ("ECLI", r.get("e")), ("CELEX", r.get("id")),
            ("Рішень Суду ЄС, що посилаються на це рішення", r.get("i")),
            ("Текст рішення", "; ".join(x for x in (stan.get(r.get("t")), "опубліковано витяг" if r.get("v") else "",
                                                       "лише французькою" if r.get("m") == "fra" else "") if x)),
            ("Резолютивна частина (неофіційний переклад)", r.get("ru")), ("Резолютивна частина (мовою оригіналу)", r.get("r")),
        ]

    def cite(r):
        ss = spravy(r)
        sp = f"у справах {', '.join(ss[:-1])} і {ss[-1]}" if len(ss) > 1 else f"у справі {ss[0]}"
        return (f"рішення {sud_r(r)}{' (' + r['k'] + ')' if r.get('k') else ''} від {data_slovamy(r.get('d', ''))} {sp}"
                f"{' «' + re.sub('«([^»]*)»', '“' + chr(92) + '1”', nazva(r)) + '»' if r.get('n') else ''}{', ' + r['e'] if r.get('e') else ''}. {EURLEX}{r['id']}")
    return dict(
        key="cj", hash="sud-ies", name="Практика Суду ЄС", unit="рішень",
        about="Рішення Суду Європейського Союзу і Загального суду ЄС за весь час (з відкритих даних Бюро публікацій ЄС — CELLAR, EUR-Lex): реквізити, склад суду, вид провадження, держава, сторони й ключові слова, галузі права, значення для України, резолютивна частина (для рішень з 2020 року). Переклад українською неофіційний і поповнюється поступово; оригінал — англійською, де її немає — французькою.",
        freq="щотижня, у понеділок", updated=meta.get("onovleno", ""), inline=True,
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("d", ""),
        title=lambda r: f"{', '.join(spravy(r))}{' — ' + nazva(r) if r.get('n') else ''}",
        line=lambda r: ", ".join(x for x in (sud(r), r.get("k"), "; ".join(r.get("p") or [])) if x),
        facets=[("haluz", "Галузь права", lambda r: [hn.get(h, h) for h in r.get("h") or []]),
                ("znachennia", "Значення для України", lambda r: [f"{z} — {zn.get(z, z)}" for z in r.get("z") or []]),
                ("derzhava", "Держава", lambda r: [dz.get(g, g) for g in r.get("g") or []])],
        fields=fields,
        # на сторінках за датою — без того, що вже є в заголовку й рядку під ним, і без кількості посилань
        # (вона щотижня змінюється в старих рішеннях — сторінки минулих років переписувалися б щоразу)
        fields_inline=lambda r: [(k, v) for k, v in fields(r) if k not in ("Суд", "Склад суду", "Вид провадження",
                                 "Сторони", "Рішень Суду ЄС, що посилаються на це рішення") and not (k == "Номер справи" and not r.get("ss"))],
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
                    ("Короткий зміст", x.get("x")), ("Рішення", docs(x)), ("Оприлюднено", fd(x.get("op"))),
                    ("Вступну та резолютивну частини оприлюднено", fd(x.get("vrr")))]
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
        freq="позиції lpd — щотижня, у понеділок; нові постанови ВП ВС — після перевірки, зазвичай за кілька днів", updated=f"{o[2]}-{o[1]}-{o[0]}" if len(o) == 3 else "",
        recs=recs, id=lambda x: str(x["i"]), date=lambda x: x.get("d", ""), title=lambda x: x["n"],
        line=lambda x: f"{R_VS.get(x['r'])}, {x.get('s','')}" + (f", справа № {x['ms']}" if x.get("ms") else "") + (f" — {x['c']}" if x.get("c") and x["c"] != "чинна" else ""),
        facets=[("riven", "Рівень", lambda x: [R_VS.get(x["r"], "")]),
                ("sud", "Суд (зразкові справи, ВП, ОП, палати)", lambda x: [x.get("s", "")] if x["r"] <= 4 else []),
                ("typ", "Тип питання", lambda x: [typy.get(x.get("t"), x.get("t", ""))] if x.get("t") else []),
                ("haluz", "Галузь", lambda x: [f"{HG.get(h,'')}: {HN.get(h, h)}" for h in x.get("h") or []]),
                ("vidstup", "Відступи від практики", lambda x: [x["c"]] if x.get("c") in ("містить відступ", "від неї відступлено") else [])],
        fields=fields,
        links=lambda x: [("Постанова в ЄДРСР", f"https://reyestr.court.gov.ua/Review/{str(x['i'])[2:]}")]
                         + [(f"Окрема думка {i + 1} (ЄДРСР)", f"https://reyestr.court.gov.ua/Review/{o}") for i, o in enumerate(x.get("od") or [])] if x.get("dg")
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
        v = r.get("vp")                 # з раунду 5: кілька постанов щодо того самого рішення ВРП — список
        for i in (v if isinstance(v, list) else ([v] if v else [])):
            x = by.get(i, {}); out.append(f"постанова ВП ВС № {x.get('n','')} від {fmt(x.get('d'))}" + (f" — рішення ВРП {x['dv']}" if x.get("dv") else ""))
        if r.get("dpx"): out.append(f"рішення Дисциплінарної палати № {rid(r['dpx'])}")
        if r.get("dod"):
            x = by.get(r["dod"], {}); out.append(f"додаткова до постанови ВП ВС № {x.get('n','')} від {fmt(x.get('d'))}")
        for i in r.get("zg") or []:
            out.append(f"згадано (не переглядається): {'рішення ВРП' if i.startswith('ВРП') else 'рішення Дисциплінарної палати'} № {rid(i)}")
        for i in r.get("vpx") or []:
            x = by.get(i, {}); out.append(f"постанова ВП ВС № {x.get('n','')} від {fmt(x.get('d'))}")
        return "\n".join(out) + ("\n(встановлено автоматично за номером рішення в назві чи тексті)" if out else "")

    STJD = {"реєстр": " (за реєстром стягнень ВРП на data.gov.ua; у тексті рішення стягнення не знайдено)",
            "успадковано": " (рішення палати залишено без змін — стягнення з рішення палати за назвою, не звірено за особами)",
            "текст рішення ДП": " (вид — з тексту рішення палати щодо суддів, рішення щодо яких залишено без змін)",
            "текст рішення ВРП": " (вид — з тексту рішення ВРП, яким змінено стягнення)",
            "тексти рішень ДП і ВРП": " (вид — з текстів рішень палати й ВРП за результатами перегляду щодо кожного судді)"}
    PTD = {"текст": "за текстом постанови", "реєстр": "за реєстром постанов — не звірено з текстом", "попередній файл": "за попередньою перевіркою тексту"}
    KV_GR = [("kv", "Підстава відкриття справи", ""), ("kvz", "Згадано в мотивуванні", " (не означає «встановлено»; потребує звірки)"),
             ("kvnv", "У відкритті справи відмовлено", ""), ("kvnr", "Після розгляду ознак не встановлено", ""),
             ("kvnn", "Ознак не встановлено (стадію не визначено)", " (з тексту не видно, чи це відмова відкрити справу, чи висновок після розгляду)"),
             ("kvn", "Ознак не встановлено або справу не відкривали", ""),      # старі дані до раунду 5
             ("kvr", "За реєстром, стадію не встановлено", " (текст рішення не опрацьовано)")]

    def kvalif(r):
        return "\n".join(f"{h}: " + "; ".join((lambda k: k + (" — " + kvs[k] if kvs.get(k) else ""))(x.replace(" ч. 1 ст. 106", ""))
                                              for x in r[pole]) + n for pole, h, n in KV_GR if r.get(pole))
    PT = {"по суті": "перегляд рішення ВРП по суті", "процесуальна": "процесуальна (повернення, відмова у відкритті, перегляд ухвали)",
          "додаткова": "додаткова постанова (судові витрати тощо)", "кадрова": "кадровий спір (звільнення, подання, призначення)"}

    def osoby(r):
        return "\n".join(f"{x.get('o')} — {x.get('diia')}" + (f": {x['stj']}" if x.get("stj") else "")
                         + (f" (позбавлення доплат: {x['doplaty']})" if x.get("doplaty") and x["doplaty"] != "так" else "")
                         for x in r.get("osoby") or [])

    def fields(r):
        return [("Орган", org.get(r["o"], r["o"])), ("Дата", fmt(r.get("d"))), ("Номер", r.get("n")),
                ("Описку виправлено", "; ".join(f"ухвала № {u['n']} від {fmt(u.get('d'))}" + (f" (у відкритих даних ВРП рішення має помилковий номер {u['nn']})" if u.get("nn") else "") for u in r.get("vo") or [])),
                ("Провадження", r.get("pr")),
                ("Тип постанови", (PT.get(r.get("pt"), r.get("pt") or "не визначено") + (" — " + PTD.get(r.get("ptd"), r.get("ptd")) if r.get("ptd") else "")) if r["o"] == "ВП ВС" else ""),
                ("Предмет оскарження", f"рішення {r.get('pred_org') or 'ВРП'} № {r['pred']}" + (f" — {r['predu']}" if r.get("predu") else "") if r.get("pred") else ""),
                ("Суд", r.get("s")), ("Результат", "; ".join([r.get("rs", "") + (" (щодо інших суддів — відмовлено у притягненні)" if r.get("zm") and not r.get("rs", "").startswith("змішане") else "")] + [x for x in r.get("rz") or [] if x not in r.get("rs", "") and x not in ("притягнуто", "відмовлено у притягненні", "залишено без змін", "скасовано", "змінено", "рішення залишено без змін", "рішення скасовано")]).strip("; ")),
                ("Результати щодо суддів", osoby(r)),
                ("Джерело результату перегляду", {"текст рішення ВРП": "текст рішення ВРП щодо кожного судді", "назва рішення ВРП": "назва рішення ВРП"}.get(r.get("rpd"), "") if r["o"] == "ВРП" else ""),
                ("Короткий зміст", r.get("rez")), ("Стягнення", "; ".join(r.get("stj") or []) + (STJD.get(r.get("stjd"), "") if r.get("stj") else "")),
                ("Ключові позиції", "\n".join("— " + x for x in r.get("poz") or [])),
                ("Кваліфікація (ч. 1 ст. 106 Закону «Про судоустрій і статус суддів»)", kvalif(r)),
                ("Теми", " · ".join(temy.get(t, t) for t in r.get("tm") or [])),
                ("Історія справи" + (" (повторний розгляд після скасування ВП ВС)" if r.get("povt") else ""), "\n".join(
                    f"{i + 1}) {sh.get(by[x]['o'], by[x]['o'])}, {fmt(by[x].get('d'))} № {by[x].get('n','')} — {by[x].get('rs','')}" + (" (це рішення)" if x == r["id"] else "")
                    for i, x in enumerate(r.get("lan") or []) if x in by) if len(r.get("lan") or []) > 1 else ""),
                ("Ланцюжок перегляду", chain(r) if len(r.get("lan") or []) <= 1 else "")]

    def links(r):
        return [("Сторінка рішення на hcj.gov.ua", r.get("hcj")), ("Текст рішення (hcj.gov.ua)", r.get("hcjf")),
                ("Текст постанови в ЄДРСР", r.get("edrsr"))] + \
               [(f"Окрема думка {i + 1} ({'ЄДРСР' if 'reyestr.court.gov.ua' in u else 'hcj.gov.ua'})", u) for i, u in enumerate(r.get("od") or [])
                if "hcj.gov.ua" in u or u.startswith("https://reyestr.court.gov.ua/Review/")] + \
               [(f"Ухвала про виправлення описки № {u['n']} (hcj.gov.ua)", u.get("u")) for u in r.get("vo") or []]

    def cite(r):
        kind = "постанова" if r["o"] == "ВП ВС" else "рішення"
        u = r.get("hcj") or r.get("edrsr") or ""
        return f"{org.get(r['o'], r['o'])}, {kind} від {fmt(r.get('d'))} № {r.get('n','')}{' (провадження № ' + r['pr'] + ')' if r.get('pr') else ''} — {r.get('t','')}{' ' + u if u else ''}"

    return dict(
        key="ua", hash="ua", name="Українська дисциплінарна практика щодо суддів (Дисциплінарні палати, ВРП, Велика Палата ВС)", unit="рішень",
        about="Рішення Дисциплінарних палат Вищої ради правосуддя по суті, рішення ВРП за скаргами на них і постанови Великої Палати Верховного Суду в дисциплінарних справах суддів, з ланцюжками перегляду. Суддів названо першою літерою прізвища.",
        freq="щотижня, у понеділок, а нові постанови ВП ВС — після перевірки, зазвичай за кілька днів; рішення ДП і ВРП — з відкритих даних ВРП (надходять туди із затримкою 1–2 місяці)"
             + ("; останні акти: " + "; ".join(f"{sh.get(o, o)} — {fmt(d)}" for o, d in (meta.get("ostannii_akt") or {}).items() if d) if meta.get("ostannii_akt") else "")
             + ("; відомі прогалини: " + "; ".join(f"{p.get('data')} — {p.get('opys')}" for p in meta.get("prohalyny") or []) if meta.get("prohalyny") else ""),
        updated=meta.get("onovleno", ""),
        recs=recs, id=lambda r: r["id"], date=lambda r: r.get("d", ""), title=lambda r: r.get("t", ""),
        line=lambda r: f"{sh.get(r['o'], r['o'])} № {r.get('n','')} — {r.get('rs') or '; '.join(r.get('rz') or [])}" + (f"; {', '.join(r['stj'])}" if r.get("stj") else ""),
        facets=[("orhan", "Орган", lambda r: [org.get(r["o"], r["o"])]),
                ("vyd", "Вид рішення", lambda r: [r.get("v", "")]),
                ("typ", "Тип постанови ВП ВС", lambda r: [PT.get(r.get("pt"), r.get("pt") or "не визначено")] if r["o"] == "ВП ВС" else []),
                ("kvalifikatsiia", "Підстава відкриття (ч. 1 ст. 106 Закону)", lambda r: r.get("kv") or []),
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
        ("stjd", "звідки вид стягнення: «текст» — резолютивна частина самого рішення; «текст рішення ДП» / «текст рішення ВРП» / «тексти рішень ДП і ВРП» — для ВРП за результатами перегляду щодо кожного судді; «реєстр» — лише набір «Притягнення до дисциплінарної відповідальності» (data.gov.ua); «успадковано» — за назвою: ВРП залишила без змін рішення палати з одним видом стягнення"),
        ("rpd", "для ВРП: звідки результат перегляду — «текст рішення ВРП» (щодо кожного судді) чи «назва рішення ВРП»"),
        ("osoby", "результати щодо кожного судді в межах акта: [{o: «суддя N», diia, stj, doplaty}] (без імен; для ВРП — номер судді з рішення палати)"),
        ("kvz", "пункти ч. 1 ст. 106, згадані в мотивуванні (не означає «встановлено»)"), ("kvnv", "пункти, за якими у відкритті справи відмовлено"),
        ("kvnr", "пункти, щодо яких після розгляду ознак не встановлено (пункт може бути і в kv: справу відкрито, а проступку не встановлено)"),
        ("kvnn", "пункти, щодо яких ознак не встановлено, але стадію з тексту не визначено"),
        ("kvr", "пункти з реєстру, стадію не встановлено (текст рішення не опрацьовано)"), ("kvd", "«відкриття», якщо kv підтверджено текстом"),
        ("pt", "для ВП ВС: тип постанови — по суті, процесуальна, додаткова, кадрова; ptd — звідки (текст, реєстр, попередній файл)"),
        ("pred", "для ВП ВС: номер оскарженого акта з позовних вимог; pred_org — ВРП чи ВРЮ; predu — сторінка акта на hcj.gov.ua"), ("zg", "для ВП ВС: рішення вкладки, лише згадані в постанові (не переглядаються)"),
        ("dod", "для додаткової постанови ВП ВС: основна постанова"),
        ("kv", "підстава відкриття, підтверджена текстом рішення: пункти ч. 1 ст. 106 Закону «Про судоустрій і статус суддів», напр. «п. 1 «а» ч. 1 ст. 106»; короткий зміст пунктів — meta.kvalifikatsii"),
        ("tm", "коди тем; назви — meta.temy"), ("rez", "короткий зміст рішення"), ("poz", "ключові позиції ВП ВС з номерами пунктів (для постанов)"),
        ("hcj", "сторінка рішення на hcj.gov.ua"), ("hcjf", "файл тексту рішення на hcj.gov.ua"), ("edrsr", "постанова ВП ВС у ЄДРСР"),
        ("od", "окремі думки — файли на hcj.gov.ua (список); для постанов ВП ВС — документи в ЄДРСР"),
        ("vo", "ухвали про виправлення описки: [{n — номер, d — дата, u — файл на hcj.gov.ua, nn — помилковий номер рішення у відкритих даних ВРП}] (лише коли є; з 23.11.2023)"),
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
        ("op", "дата оприлюднення в ЄДРСР"), ("vrr", "дата оприлюднення вступної та резолютивної частин, якщо вони з'явилися раніше за повний текст"), ("vr", "вид документа"), ("c", "«містить відступ», якщо ВП відступила від висновку"),
        ("od", "окремі думки до постанови — номери документів у ЄДРСР (список; лише коли є)"),
        ("ds", "реквізити: [номер справи, дата, номер провадження, вид, номер документа в ЄДРСР]"), ("t, h, rb", "тип питання, галузі, рубрики (зазвичай порожні)"),
    ], ""),
    ("dani/cj.json", "Практика Суду ЄС (Суд справедливості і Загальний суд)", "rishennia", [
        ("id", "CELEX (напр. 62019CJ0791)"), ("s", "номер справи (C-… — Суд справедливості, T-… — Загальний суд)"), ("ss", "номери всіх об'єднаних справ (список)"),
        ("d", "дата рішення"), ("u", "суд: C — Суд справедливості, T — Загальний суд"), ("k", "склад суду (Велика палата, повний склад, палата)"),
        ("p", "вид провадження (список)"), ("g", "держава (коди ISO 3166-1 alpha-3; назви — derzhavy): у преюдиційних справах — держава суду, що звернувся; у позовах про невиконання зобов'язань — держава-відповідач"),
        ("n, nu", "сторони мовою оригіналу й українською (nu — лише коли відрізняється)"), ("w, wu", "ланцюжок ключових слів мовою оригіналу (є не в усіх рішеннях) і в неофіційному перекладі (wu — коли перекладено)"), ("zs", "національний суд, що звернувся з преюдиційним запитом"),
        ("h", "коди галузей права (назви й значення — масив haluzi: [код, назва, вид значення])"), ("z", "вид значення для України (meta.znachennia): 1 — міжнародний договір України прямо відсилає до практики Суду ЄС; 2 — наближення законодавства; 3 — загальні стандарти правовладдя й прав людини; 4 — лише внутрішні справи ЄС"),
        ("dp, ga", "суддя-доповідач і генеральний адвокат"), ("e", "ECLI"), ("i", "кількість рішень Суду ЄС, що посилаються на це рішення"),
        ("t", "текст: reziume — англійською й французькою лише резюме; nema — лише мовою провадження"), ("m", "fra — текст лише французькою"), ("v", "1 — опубліковано витяг"),
        ("ru", "резолютивна частина в неофіційному перекладі (коли перекладено)"), ("r", "резолютивна частина мовою оригіналу (для рішень з року meta.rezoliutyvna_z); у рішень з полем ru — в окремому файлі dani/cj/oryhinal/<рік>.json: {id: текст}"), ("a", "дата додавання рішення на вкладку (у рішень першого випуску поля немає)"),
    ], "meta: onovleno — дата оновлення; ostannia_data — дата найновішого рішення; arkhiv — кількість рішень архіву (dani/cj/<рік>.json, ті самі поля без r; перелік — dani/cj/index.json); dzherelo — джерело й умови"),
    ("dani/k.json", "Зарубіжна конституційна практика", "rishennia", [
        ("id", "ідентифікатор «код країни:номер рішення»"), ("court, country, court_name", "код суду, країна, назва суду"), ("date", "дата рішення"), ("published", "дата оприлюднення"),
        ("number", "номер рішення"), ("kind_uk", "вид рішення"), ("title_uk", "назва українською"), ("act_uk", "предмет перевірки (акт)"), ("result", "результат перевірки"),
        ("summary_uk", "короткий зміст"), ("operative_uk", "переклад резолютивної частини"), ("keywords_uk, kategorii, pryntsypy", "ключові слова, категорії, конституційні принципи"),
        ("url, doc_url", "сторінка й текст рішення на сайті суду"), ("lang, lang_name", "мова оригіналу"), ("official", "true — офіційне джерело"),
        ("note", "примітка"), ("added, added_run", "дата додавання"), ("words", "кількість слів короткого змісту"), ("analogichni", "схожі рішення"),
        ("codices", "précis бази CODICES Венеційської комісії щодо цього рішення: [{kod, url, rub: [[код рубрики, назва українською]]}] (лише коли précis є; збіг держави, дати й номера)"),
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
         "кілька значень в одній клітинці розділено « | ». Таблиці оновлюються разом із сайтом, зазвичай щопонеділка.</p>"
         f"<h2>Таблиці CSV</h2><ul>{dl}</ul>"
         "<h2>Поля файлів JSON</h2><p>Для програмної обробки. Скорочені ключі пояснено нижче; довідники кодів — у полі meta кожного файлу.</p>" + sec,
         [("Текстова версія", "tekst/"), ("Дані: CSV і опис полів", None)], "CSV для Excel і опис полів JSON ресурсу Judex")


# ---------------- старі адреси української вкладки ----------------
PERENAPR = set()


def perenapravlennia_ua():
    """ua/perenapravlennia.json → tekst/ua/r/<стара адреса>.html: сторінка-перенаправлення на чинний запис з поясненням
    (noindex, без sitemap). Ціль має бути на вкладці — інакше помилка, і сайт не змінюється."""
    p = os.path.join(ROOT, "ua", "perenapravlennia.json")
    if not os.path.exists(p):
        return
    per = json.load(open(p, encoding="utf-8")).get("perenapravlennia", {})
    ids = {r["id"] for r in json.load(open(os.path.join(ROOT, "ua", "dani.json"), encoding="utf-8")).get("rishennia", [])}
    pysaty_perenapravlennia("ua", per, ids)


def pysaty_perenapravlennia(key, per, ids):
    """Сторінки-перенаправлення tekst/<вкладка>/r/<стара адреса>.html (раунд 3: і для вкладки d — meta.perenapravlennia
    джерела, напр. записи US-JCR, переведені на код органу). per: {старий id: {"do": новий, "prychyna": …} або новий id}."""
    for old, v in sorted(per.items()):
        v = v if isinstance(v, dict) else {"do": v, "prychyna": "запис переведено на код органу, що ухвалив рішення"}
        if v.get("do") not in ids:
            sys.exit(f"Перенаправлення {old} → {v.get('do')}: цілі немає на вкладці — сайт не змінено")
        if old in ids:
            sys.exit(f"Перенаправлення {old}: запис усе ще активний — сайт не змінено")
        rel, cil = f"tekst/{key}/r/{slug(old)}.html", f"/tekst/{key}/r/{slug(v['do'])}.html"
        write(rel, f"""<!DOCTYPE html>
<html lang="uk"><head><meta charset="utf-8"><meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url={E(cil)}"><link rel="canonical" href="{SITE}{E(cil)}">
<title>Запис перенесено — Judex</title><link rel="stylesheet" href="/tekst/s.css"></head><body>
<p>Запис «{E(old)}» перенесено: <a href="{E(cil)}">{E(v['do'])}</a>.</p><p class="m">Причина: {E(v.get('prychyna', ''))}</p>
</body></html>
""")
        PERENAPR.add(os.path.normpath(os.path.join(ROOT, rel)))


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
    ap.add_argument("--data-perevirky", default="", help="дата для dani/stan.json (типово — сьогодні; технічне поле)")
    ap.add_argument("--test-bez-publikatsii", action="store_true",
                    help="тестовий режим: непогоджені вилучення й виправлення — попередження; зібране не переноситься у файли сайту")
    a = ap.parse_args()
    global STAGE, TEST_BEZ_PUBLIKATSII
    TEST_BEZ_PUBLIKATSII = a.test_bez_publikatsii
    zamok = open(os.path.join(ROOT, ".git", "judex-tekst.lock") if os.path.isdir(os.path.join(ROOT, ".git"))
                 else os.path.join(tempfile.gettempdir(), "judex-tekst.lock"), "w")
    try:
        fcntl.flock(zamok, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("Інше оновлення текстової версії вже триває в цій теці — нічого не змінюю")
    STAGE = tempfile.mkdtemp(prefix="judex-zbirka-")
    try:
        main_zbirka(a)
    finally:
        shutil.rmtree(STAGE, ignore_errors=True)


def pereviryty_rezhym_ua(root, test):
    import hashlib, re
    origins = []
    legacy = False
    for f in ("dani.json", "perenapravlennia.json"):
        path = os.path.join(root, "ua", f)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as src:
            obj = json.load(src)
        if not test and "judex_test_only" in (obj.get("meta") or {}):
            sys.exit(f"ua/{f}: тестова збірка, публікацію заборонено")
        origins.append((obj.get("meta") or {}).get("judex_origin"))
        if f == "dani.json" and len(origins) == 1 and not os.path.exists(os.path.join(root, "ua", "perenapravlennia.json")):
            with open(path, "rb") as src:
                legacy = hashlib.sha256(src.read()).hexdigest() == "ce87265caa769978bd5daaa29c28c1327c7629e0348d3586ef457de57afa5f7d"
    if test or legacy or (not origins and not os.path.isdir(os.path.join(root, "ua"))):
        return
    o = origins[0] if origins else None
    if (len(origins) != 2 or origins[1] != o or not isinstance(o, dict) or o.get("mode") != "production"
            or set(o) != {"mode", "vypravlennia", "dubli"}
            or any(not isinstance(o[k], str) or not re.fullmatch("[0-9a-f]{64}", o[k]) for k in ("vypravlennia", "dubli"))):
        sys.exit("ua: не підтверджено походження збірки")


def main_zbirka(a):
    import datetime as dt
    pereviryty_rezhym_ua(ROOT, TEST_BEZ_PUBLIKATSII)
    perevirka = a.data_perevirky or dt.date.today().isoformat()
    stan0 = {}
    sp = os.path.join(ROOT, "dani", "stan.json")
    if os.path.exists(sp):
        try:
            stan0 = json.load(open(sp, encoding="utf-8")).get("dzherela", {})
        except ValueError:
            stan0 = {}
    stan = {}
    raw = {k: get(a.dzherela, k) for k in KEYS}
    problemy = []
    poperedni = {}
    for k in KEYS + OPT:
        try:
            poperedni[k] = poperednia_kopiia(k)
        except PoperedniaKopiia as e:
            problemy.append(f"попередня копія «{k}» пошкоджена чи неповна ({e})")
    if problemy:
        sys.exit("Попередня версія сайту не читається повністю — нові дані не з чим звірити, сайт не змінено: " + perelik_prychyn(problemy))
    for k in KEYS:
        problemy += perevirka_dzherela(k, raw[k], poperedni[k])
    if problemy:
        sys.exit("Дані джерел не пройшли перевірку — сайт не змінено, лишається попередня версія: " + perelik_prychyn(problemy))
    for k in KEYS:
        m = raw[k].get("meta") or {}
        stan[k] = {"stan": "оновлено", "dani_vid": m.get("onovleno") or m.get("updated") or "", "ostannia_dobra": perevirka}
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    for k in KEYS:                 # службові відомості джерел (адреси репозиторіїв) у копію не переносити
        (raw[k].get("meta") or {}).pop("repo", None)
    for k in ("k", "d", "vs"):
        write(f"dani/{k}.json", dump(raw[k]))
    for k in OPT:                  # необов'язкове джерело недоступне — лишається попередня копія на сайті
        x = get(a.dzherela, k, opt=True)
        prev = os.path.join(ROOT, "dani", f"{k}.json")
        if x is not None:
            pr = perevirka_dzherela(k, x, poperedni[k])
            if pr:                 # порожнє чи неповне необов'язкове джерело — як недоступне: попередня копія
                print(f"::warning::Джерело «{k}» не пройшло перевірку ({'; '.join(pr)}) — лишаю попередню копію")
                x = None
        if x is not None:
            stan[k] = {"stan": "оновлено", "ostannia_dobra": perevirka,
                       "dani_vid": (x.get("meta") or {}).get("updated") or (x.get("meta") or {}).get("onovleno") or ""}
            m = x.get("meta", {})
            print(f"Джерело «{k}»: завантажено ({m.get('count', m.get('rishen', '?'))} записів, оновлено {m.get('updated', m.get('onovleno', '?'))})")
        elif not a.dzherela and not json.loads(os.environ.get("DZHERELA") or "{}").get(k):
            print(f"Джерело «{k}»: адреси немає в секреті DZHERELA — лишаю попередню копію")
        else:
            print(f"Джерело «{k}»: не завантажено — лишаю попередню копію")
        if x is None and os.path.exists(prev):
            x = json.load(open(prev, encoding="utf-8"))
            if k == "cj":          # архів попередніх років — окремими файлами
                x["rishennia"] = cj_oryhinaly(x.get("rishennia", [])) + cj_arkhiv()
            s0 = stan0.get(k) or {}
            # перший запуск без історії стану — вік попередньої копії невідомий (раунд 3)
            stan[k] = {"stan": "попередня копія", "ostannia_dobra": s0.get("ostannia_dobra") or "вік невідомий",
                       "dani_vid": s0.get("dani_vid", "")}
        elif x is None:
            stan[k] = {"stan": "немає даних"}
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
    write("dani/vk/index.json", dump({"roky": sorted(roky, reverse=True), "kilkist": {y: len(roky[y]) for y in sorted(roky, reverse=True)}}))   # порядок не залежить від порядку входу (раунд 3, № 27)
    dj_p = os.path.join(ROOT, "vpvs", "dajdzhest.json")      # нові постанови ВП ВС — дані лежать на самому сайті
    dj_vs = json.load(open(dj_p, encoding="utf-8")) if os.path.exists(dj_p) else None
    tabs = [tab_k(raw["k"])] + ([tab_vc(raw["vc"])] if raw.get("vc") and raw["vc"].get("vysnovky") else []) + [tab_d(raw["d"])] \
        + ([tab_cj(raw["cj"])] if raw.get("cj") and raw["cj"].get("rishennia") else []) + [tab_vs(raw["vs"], raw["vk"], dj_vs)]
    ua_path = os.path.join(ROOT, "ua", "dani.json")       # українська вкладка — дані лежать на самому сайті
    if os.path.exists(ua_path):
        tabs.append(tab_ua(json.load(open(ua_path, encoding="utf-8"))))
    counts = {T["key"]: build_tab(T) for T in tabs}
    perenapravlennia_ua()
    if (raw.get("d") or {}).get("meta", {}).get("perenapravlennia"):
        pysaty_perenapravlennia("d", raw["d"]["meta"]["perenapravlennia"], {r["id"] for r in raw["d"].get("rishennia", [])})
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
    write("dani/stan.json", json.dumps({"perevireno": perevirka, "dzherela": stan}, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    # sitemap і robots
    urls = [f"{SITE}/", f"{SITE}/llms.txt"] + sorted(f"{SITE}/" + os.path.relpath(p, ROOT).replace(os.sep, "/") for p in WRITTEN
                                                     if p.endswith(".html") and p not in PERENAPR)
    if len(urls) > 50000:
        sys.exit("Понад 50 000 адрес — розбийте sitemap")
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"<url><loc>{E(u)}</loc></url>\n" for u in urls) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    pd = pd_u_vyhodi()            # персональні дані в сформованих форматах української вкладки — до заміни файлів
    if pd:
        sys.exit(f"Персональні дані в сформованих файлах ({len(pd)}) — сайт не змінено: " + "; ".join(pd[:10]))
    if POPEREDZHENNIA:
        print("ПОПЕРЕДЖЕННЯ: " + "; ".join(POPEREDZHENNIA))
    if TEST_BEZ_PUBLIKATSII:       # технічне блокування публікації: зібране лишається в тимчасовій теці й видаляється
        print("Тестовий режим: перевірки пройдено, файли сайту не змінено (публікацію заблоковано)")
        return
    removed = zaminyty()           # усе зібрано й перевірено — лише тепер змінюються файли сайту
    print(f"записів: {counts}; сторінок: {len([p for p in WRITTEN if p.endswith('.html')])}; змінено файлів: {CHANGED}; видалено: {removed}")


if __name__ == "__main__":
    main()

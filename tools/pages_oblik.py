#!/usr/bin/env python3
"""Облік випусків сайту «Judex»: яку версію опубліковано, що можна відновлювати — ПРОЄКТ, не активовано.
Автор: В'ячеслав Плескач, 22.12.2026 (редакція 6.3, за висновком аудитора щодо редакції 4). Код 0 — гаразд; 2 — зупинка.

Жодне рішення не спирається на хеш із самого пакета. Два незалежні записи:
  - розгортання середовища github-pages: GitHub створює його для завдання, яке пройшло затвердження; в адресі середовища —
    номер запуску і SHA-256 паспорта (?vypusk=<run_id>&pasport=<sha>);
  - реєстр дозволених відновлень — змінна репозиторію VIDNOVLENNIA (Settings → Variables; push її не змінює): JSON у рядку на випуск:
    {"repo","tag","release_id","pasport","derevo","revizia","zapusk","status":"dozvoleno"|"vidklykano","pidstava"}

GitHub фіксує змінні під час створення запуску (перевірено на judex-test 22.12.2026): зміна VIDNOVLENNIA не діє на запуск, що вже чекає
затвердження. Тому негайне відкликання — слово ВІДКЛИКАНО в назві Release (читається наново й після затвердження) або Reject.

  tsil     --repo <очікуваний> --url <очікувана адреса> [--pages]   репозиторій, адреса Pages, джерело = Actions, є обов'язкове затвердження
  persha   --sha <SHA>                 база ініціалізується лише раз і лише з ревізії, яку Pages справді опублікував
  baza     --out <тека> --url <сайт>   підтверджена база планового випуску (без неї — зупинка); у GITHUB_OUTPUT — tag, persha
  vidkat   --tag <тег> --out <тека>    ціль відкату за реєстром; архів звіряється з SHA паспорта з реєстру до розпакування
  dozvil   --tag <тег>                 повторна перевірка цілі після затвердження
  zapys    --typ baza|vypusk|vidkat --arkhiv <tar.gz> --pasport <файл> --revizia <SHA> [--dzherelo <тег>]   Release і рядок для реєстру
"""
import argparse, json, os, re, subprocess, sys, tarfile, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pages_zvirka as pz
from pages_vorota import Stop, odnokliuchovyi, sha

REPO, TEH = os.environ.get("GITHUB_REPOSITORY", ""), re.compile(r"(baza|vypusk|vidkat)-[0-9]+-[0-9]+")
HEX = re.compile(r"[0-9a-f]{64}")
POLIA = {"repo", "tag", "release_id", "pasport", "derevo", "revizia", "zapusk", "status", "pidstava"}


def gh(*a, nema=False):
    r = subprocess.run(["gh", *a], capture_output=True, text=True)
    if r.returncode:
        if nema and "404" in r.stderr:
            return None
        raise Stop("GitHub відхилив запит " + " ".join(a[:2])[:120] + ": " + " ".join(r.stderr.split())[:300])
    return r.stdout


def api(shliakh, nema=False, storinky=False):
    s = gh("api", *(["--paginate", "--slurp"] if storinky else []), f"repos/{REPO}/{shliakh}", nema=nema)
    if s is None:
        return None
    x = json.loads(s)
    return [e for p in x for e in p] if storinky else x


def vyvid(**k):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as o:
        o.writelines(f"{a}={b}\n" for a, b in k.items())


def pidsumok(t):
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as o:
            o.write(t + "\n")


def relizy():
    """Усі сторінки, а не останні 50; без чернеток і записів без дати; лише створені процесом."""
    return [r for r in api("releases?per_page=100", storinky=True) if not r["draft"] and r.get("published_at")
            and TEH.fullmatch(r["tag_name"]) and r["author"]["login"] == "github-actions[bot]"]


def reiestr():
    out = {}
    for n, l in enumerate((os.environ.get("VIDNOVLENNIA") or "").splitlines(), 1):
        if not l.strip():
            continue
        try:
            z = json.loads(l, object_pairs_hook=odnokliuchovyi)
        except ValueError:
            raise Stop(f"реєстр відновлень: рядок {n} — не JSON")
        if set(z) != POLIA or z["status"] not in ("dozvoleno", "vidklykano") or not HEX.fullmatch(str(z["pasport"])) \
                or not HEX.fullmatch(str(z["derevo"])) or not str(z["pidstava"]).strip() or z["tag"] in out:
            raise Stop(f"реєстр відновлень: рядок {n} неповний, повторний чи з невідомим статусом")
        out[z["tag"]] = z
    return out


def dozvolenyi(tag):
    if not TEH.fullmatch(tag or ""):
        raise Stop("тег цілі має вигляд baza-…, vypusk-… або vidkat-…")
    z = reiestr().get(tag)
    if not z:
        raise Stop(f"{tag}: немає в реєстрі дозволених відновлень")
    if z["status"] != "dozvoleno":
        raise Stop(f"{tag}: випуск відкликано")
    r = [x for x in relizy() if x["tag_name"] == tag]
    if r and "ВІДКЛИКАНО" in (r[0].get("name") or "").upper():
        raise Stop(f"{tag}: випуск відкликано (позначка в назві Release)")
    if len(r) != 1 or z["repo"] != REPO or str(z["release_id"]) != str(r[0]["id"]) or f"Ревізія: {z['revizia']}" not in (r[0].get("body") or "").splitlines() \
            or str(z["zapusk"]) != tag.split("-")[1]:
        raise Stop(f"{tag}: запис реєстру не відповідає Release")
    return z


def zavantazhyty(tag, ochik, out, derevo=None):
    """Пакет із Release; очікуваний SHA паспорта — ззовні; розпакування лише після звірки."""
    gh("release", "download", tag, "-D", out, "-p", "sajt.tar.gz", "-p", "pasport.json")
    ps, tar = os.path.join(out, "pasport.json"), os.path.join(out, "sajt.tar")
    p = pz.chytaty(ps, ochik)
    if derevo and p["nova"] != derevo:
        raise Stop("відбиток дерева в реєстрі інший")
    with open(tar, "xb") as o:
        if subprocess.run(["gzip", "-dc", os.path.join(out, "sajt.tar.gz")], stdout=o, stderr=subprocess.DEVNULL).returncode:
            raise Stop("архів пошкоджено")
    pz.paket(argparse.Namespace(tar=tar, pasport=ps, sha=ochik))
    with tarfile.open(tar) as z:
        z.extractall(os.path.join(out, "sajt"), filter="data")


def tsil(a):
    if REPO != a.repo:
        raise Stop(f"процес запущено не в тому репозиторії: {REPO}")
    for s in ("github-pages", "persha-baza"):
        e = api(f"environments/{s}", nema=True)
        if not e or not any(r["type"] == "required_reviewers" and r.get("reviewers") for r in e.get("protection_rules", [])):
            raise Stop(f"середовище {s}: немає обов'язкового затвердження власником")
    p = api("pages", nema=True)
    if not p or p["html_url"].rstrip("/") != a.url.rstrip("/"):
        raise Stop("адреса Pages не збігається з очікуваною")
    if a.pages and p["build_type"] != "workflow":
        raise Stop("Pages ще публікує з гілки, а не через Actions")
    print(f"ЦІЛЬ: {REPO} → {p['html_url']} ({p['build_type']})")


def rozghortannia():
    """Останнє успішне розгортання github-pages: (run_id, SHA паспорта, ревізія); без міток — (None, None, ревізія); немає — None."""
    for d in sorted(api("deployments?environment=github-pages&per_page=100", storinky=True), key=lambda x: x["id"], reverse=True):
        st = [s for s in api(f"deployments/{d['id']}/statuses?per_page=100", storinky=True) if s["state"] == "success"]
        if st:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(st[0].get("environment_url") or "").query)
            v, p = q.get("vypusk", [""])[0], q.get("pasport", [""])[0]
            return (v, p, d["sha"]) if v.isdigit() and HEX.fullmatch(p) else (None, None, d["sha"])
    return None


def persha(a):
    if any(r["tag_name"].startswith("baza-") for r in relizy()):
        raise Stop("першу базу вже збережено; повторна ініціалізація заборонена")
    r = rozghortannia()
    if r and r[0]:
        raise Stop("вже є випуск, розгорнутий цим процесом; перша база не потрібна")
    # не pages/builds/latest: на judex-test 22.12.2026 цей запит не назвав ревізії, яку Pages справді розгорнув після скасованої збірки
    if not r or r[2] != a.sha:
        raise Stop(f"Pages опублікував іншу ревізію, ніж названо ({(r or [None] * 3)[2]})")
    print("ПЕРША БАЗА: Pages опублікував саме цю ревізію")


def baza(a):
    rel, d, rv = relizy(), rozghortannia(), reiestr()
    if d and d[0]:
        kand = [r["tag_name"] for r in rel if r["tag_name"].split("-")[1] == d[0] and not r["tag_name"].startswith("baza-")]
        tag = None
        for t in kand:
            if sha(gh("release", "download", t, "-p", "pasport.json", "-O", "-").encode()) == d[1]:
                tag = t; break
        if not tag:
            raise Stop(f"запуск {d[0]} розгорнуто, а його Release немає; повторити його завдання «zberezhennia», тоді — новий випуск")
        ochik = d[1]
    else:
        b = [r["tag_name"] for r in rel if r["tag_name"].startswith("baza-")]
        if len(b) != 1:
            raise Stop("підтвердженої бази немає або вона неоднозначна")
        tag, ochik = b[0], dozvolenyi(b[0])["pasport"]
    nazva = next(r.get("name") or "" for r in rel if r["tag_name"] == tag)
    if rv.get(tag, {}).get("status") == "vidklykano" or "ВІДКЛИКАНО" in nazva.upper():
        raise Stop(f"{tag}: опубліковану версію відкликано; спершу відкат на іншу допущену")
    if tag.startswith("vidkat-") and (os.environ.get("PISLIA_VIDKATU") or "").strip() != tag:
        raise Stop(f"останнім був відкат {tag}; нові випуски — після звірки причини (змінна PISLIA_VIDKATU)")
    zavantazhyty(tag, ochik, a.out)
    pz.zhyva(argparse.Namespace(pasport=os.path.join(a.out, "pasport.json"), stan="nova", url=a.url, sprob=1, pauza=0))
    vyvid(tag=tag, persha="tak" if tag.startswith("baza-") else "ni")
    print(f"БАЗА: {tag}")


def vidkat(a):
    z = dozvolenyi(a.tag)
    zavantazhyty(a.tag, z["pasport"], a.out, z["derevo"])
    vyvid(revizia=z["revizia"])
    print(f"ЦІЛЬ ВІДКАТУ: {a.tag}")


def dozvil(a):
    dozvolenyi(a.tag)
    print(f"ДОЗВІЛ ЧИННИЙ: {a.tag}")


def zapys(a):
    run, spr = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
    tag = f"{a.typ}-{run}-{spr}"
    b = open(a.pasport, "rb").read()
    opys = {"baza": "Прийнята чинна версія", "vypusk": "Перевірений і розгорнутий пакет", "vidkat": f"Відновлено {a.dzherelo}"}[a.typ]
    gh("release", "create", tag, a.arkhiv, a.pasport, "--prerelease", "--title", tag, "--notes", f"{opys}\n\nРевізія: {a.revizia}")   # без --target: ревізія може мати іншу версію процесу
    for _ in range(6):                              # перелік Releases може оновитися із запізненням
        r = [x for x in relizy() if x["tag_name"] == tag]
        if r:
            break
        time.sleep(5)
    if len(r) != 1:
        raise Stop("створений Release не знайдено")
    z = {"repo": REPO, "tag": tag, "release_id": r[0]["id"], "pasport": sha(b), "derevo": json.loads(b)["nova"], "revizia": a.revizia,
         "zapusk": int(run), "status": "dozvoleno", "pidstava": ""}
    pidsumok(f"**{tag}** — {opys}.\n\nЩоб дозволити відновлення цієї версії, додайте рядок до змінної VIDNOVLENNIA і впишіть підставу:\n\n"
             f"```\n{json.dumps(z, ensure_ascii=False)}\n```")
    print(f"ЗБЕРЕЖЕНО: {tag}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0]); sp = ap.add_subparsers(dest="cmd", required=True)
    for c, ob, neob in (("tsil", ("repo", "url"), ()), ("persha", ("sha",), ()), ("baza", ("out", "url"), ()), ("vidkat", ("tag", "out"), ()),
                        ("dozvil", ("tag",), ()), ("zapys", ("typ", "arkhiv", "pasport", "revizia"), ("dzherelo",))):
        p = sp.add_parser(c); [p.add_argument("--" + x, required=True) for x in ob]; [p.add_argument("--" + x, default="") for x in neob]
        if c == "tsil":
            p.add_argument("--pages", action="store_true")
    a = ap.parse_args()
    try:
        globals()[a.cmd](a)
    except Stop as e:
        print(f"СТОП: {e}"); sys.exit(2)
    except Exception as e:
        print(f"СТОП: {type(e).__name__}"); sys.exit(2)


if __name__ == "__main__":
    main()

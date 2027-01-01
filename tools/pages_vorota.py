#!/usr/bin/env python3
"""Ворота публікації сайту «Judex» — ПРОЄКТ для аудиту (раунд 8), не активовано. Автор: В'ячеслав Плескач, 21.12.2026.

Єдиний артефакт = остання опублікована версія + чотири файли даних кандидата + похідні файли, зібрані довіреним tekst.py.
Із коміту кандидата беруться лише байти чотирьох файлів ua/ і vpvs/ (git cat-file blob); код кандидата не виконується.

  perevirka     --opublikovane <тека> --kandydat <клон> --sha <коміт> --sdi <довірений sdi-tools> --khab <довірений хаб>
                [--dzherela <тека джерел tekst.py; без неї — секрети DZHERELA*>] --artefakt <нова тека> --manifest <файл> [--data-perevirky РРРР-ММ-ДД]
  rozghortannia --artefakt <тека> --manifest <файл> --tsil <символьне посилання «живої» версії>   (локальна модель Pages)
  vidkat        ті самі параметри: повернення раніше перевіреного артефакту — без звірки бази, але зі звіркою байтів

Код 0 — виконано; 2 — зупинка, опублікована версія лишається чинною. Тестового режиму у воріт немає: позначка тесту = зупинка.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile

FAILY = ("ua/dani.json", "ua/perenapravlennia.json", "ua/dodatky.json", "vpvs/dajdzhest.json")
# із довіреної ревізії хаба: сторінка й код; решта — з опублікованої версії або зібране наново
KOD = ("index.html", "README.md", ".nojekyll", "tools")
SKILKY, DOVZHYNA = 100, 400          # межі журналу: стільки причин і стільки знаків у кожній


class Stop(Exception):
    pass


def sha(b):
    return hashlib.sha256(b).hexdigest()


def vidbytok(root):
    """Один хеш усього дерева: шлях + вміст; символьні посилання заборонено."""
    h, n = hashlib.sha256(), 0
    for d, ds, fs in os.walk(root):
        ds.sort()
        for f in sorted(fs) + [x for x in ds if os.path.islink(os.path.join(d, x))]:
            p = os.path.join(d, f)
            if os.path.islink(p) or not os.path.isfile(p):
                raise Stop("у дереві є посилання чи особливий файл")
            r = os.path.relpath(p, root).replace(os.sep, "/")
            h.update(r.encode() + b"\0" + hashlib.sha256(open(p, "rb").read()).digest())
            n += 1
    return h.hexdigest(), n


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True)


def revizia(repo):
    r = git(repo, "rev-parse", "HEAD")
    if r.returncode or git(repo, "status", "--porcelain").stdout.strip():
        raise Stop("довірена копія не є чистим комітом")
    return r.stdout.decode().strip()


def z_kandydata(repo, commit):
    if git(repo, "cat-file", "-e", commit + "^{commit}").returncode:
        raise Stop("коміту кандидата немає")
    out = {}
    for f in FAILY:
        r = git(repo, "cat-file", "blob", f"{commit}:{f}")
        if not r.returncode:
            out[f] = r.stdout
    return out


def z_dysku(root):
    return {f: open(os.path.join(root, f), "rb").read() for f in FAILY if os.path.isfile(os.path.join(root, f))}


def odnokliuchovyi(pary):
    o = dict(pary)
    if len(o) != len(pary):
        raise Stop("повтор ключа в JSON")
    return o


def rozbir(bajty):
    return {f: json.loads(b, object_pairs_hook=odnokliuchovyi) for f, b in bajty.items()}


def prychyny_tekst(stderr):
    """Причини відмови tekst.py для журналу. Перелік перевірки (рядки «  – …», tekst.perelik_prychyn) — увесь, кожна причина
    окремим рядком (з 01.01.2027, № 577); будь-яка інша помилка — лише останній рядок до 160 знаків: журнал публічний."""
    r = [x for x in stderr.strip().splitlines() if x.strip()] or ["?"]
    n = len(r)
    while n and r[n - 1].startswith("  – "):
        n -= 1
    if n == len(r) or not n:
        return r[-1][:160]
    pr = [x if len(x) <= DOVZHYNA else x[:DOVZHYNA] + " … (обрізано)" for x in r[n:]]
    return "\n".join([r[n - 1][:200]] + pr[:SKILKY] + ([f"  … і ще {len(pr) - SKILKY}"] if len(pr) > SKILKY else []))


def perevirka(a):
    if os.path.lexists(a.artefakt) or os.path.exists(a.manifest):
        raise Stop("тека артефакту чи маніфест уже існує")
    man = {"kandydat": a.sha, "sdi": revizia(a.sdi), "khab": revizia(a.khab)}
    man["baza"], _ = vidbytok(a.opublikovane)
    stare, nove = z_dysku(a.opublikovane), z_kandydata(a.kandydat, a.sha)
    man["faily"] = {f: sha(b) for f, b in nove.items()}
    if nove == stare:
        man["s5"] = "дані ua/ і vpvs/ побайтово ті самі, що в опублікованій версії"
    else:
        sys.path.insert(0, os.path.abspath(a.sdi))
        import ua_sait
        problemy, _ = ua_sait.perevirka_publikatsii(rozbir(stare), rozbir(nove), (), False)
        znykly = sorted(set(stare) - set(nove))
        if znykly:
            problemy.append(f"видалено файли: {znykly}")
        if problemy:
            raise Stop(f"С5: {len(problemy)} зауважень; перше: {problemy[0][:140]}")
        man["s5"] = "пройдено"
    shutil.copytree(a.opublikovane, a.artefakt)
    for x in KOD:
        d, s = os.path.join(a.artefakt, x), os.path.join(a.khab, x)
        shutil.rmtree(d) if os.path.isdir(d) else (os.path.exists(d) and os.remove(d))
        if os.path.isdir(s):
            shutil.copytree(s, d, ignore=shutil.ignore_patterns("__pycache__"))
        elif os.path.exists(s):
            shutil.copyfile(s, d)
    for f, b in nove.items():
        os.makedirs(os.path.dirname(os.path.join(a.artefakt, f)), exist_ok=True)
        with open(os.path.join(a.artefakt, f), "wb") as o:
            o.write(b)
    with tempfile.TemporaryDirectory() as tmp:      # без .git замок tekst.py — спільний файл у TMPDIR; тут — окремий на збірку
        r = subprocess.run([sys.executable, "-I", os.path.join(a.artefakt, "tools/tekst.py")]
                           + (["--dzherela", os.path.abspath(a.dzherela)] if a.dzherela else [])
                           + (["--data-perevirky", a.data_perevirky] if a.data_perevirky else []),
                           capture_output=True, text=True, env={**os.environ, "TMPDIR": tmp})
    if r.returncode:
        raise Stop("tekst.py: " + prychyny_tekst(r.stderr))
    if {f: sha(b) for f, b in z_dysku(a.artefakt).items()} != man["faily"]:
        raise Stop("файли даних в артефакті відрізняються від перевірених")
    if revizia(a.sdi) != man["sdi"] or revizia(a.khab) != man["khab"]:
        raise Stop("довірені копії змінилися під час перевірки")
    man["artefakt"], man["failiv"] = vidbytok(a.artefakt)
    with open(a.manifest, "x", encoding="utf-8") as o:
        json.dump(man, o, ensure_ascii=False, indent=1)
    print(f"ВОРОТА: пройдено; С5 — {man['s5']}; файлів {man['failiv']}; артефакт {man['artefakt'][:16]}")


def rozghortannia(a):
    man = json.load(open(a.manifest, encoding="utf-8"))
    if a.cmd != "vidkat" and vidbytok(os.path.realpath(a.tsil))[0] != man["baza"]:
        raise Stop("опублікована версія змінилася після перевірки — повторити перевірку від нової бази")
    if vidbytok(a.artefakt)[0] != man["artefakt"]:
        raise Stop("артефакт змінено після перевірки")
    tmp = a.tsil + ".nove"
    os.symlink(os.path.abspath(a.artefakt), tmp)
    os.replace(tmp, a.tsil)
    print("ВІДКОЧЕНО (локальна ціль)" if a.cmd == "vidkat" else "РОЗГОРНУТО (локальна ціль)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("perevirka")
    for x in ("opublikovane", "kandydat", "sha", "sdi", "khab", "artefakt", "manifest"):
        p.add_argument("--" + x, required=True)
    p.add_argument("--dzherela", default=""); p.add_argument("--data-perevirky", default="")
    for c in ("rozghortannia", "vidkat"):
        r = sp.add_parser(c)
        for x in ("artefakt", "manifest", "tsil"):
            r.add_argument("--" + x, required=True)
    a = ap.parse_args()
    try:
        {"perevirka": perevirka, "rozghortannia": rozghortannia, "vidkat": rozghortannia}[a.cmd](a)
    except Stop as e:
        print(f"СТОП: {e}")
        sys.exit(2)
    except Exception as e:                       # будь-яка невідома помилка — теж зупинка
        print(f"СТОП: {type(e).__name__}")
        sys.exit(2)


if __name__ == "__main__":
    main()

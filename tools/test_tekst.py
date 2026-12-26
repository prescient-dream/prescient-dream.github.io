#!/usr/bin/env python3
"""Сценарії відмов tools/tekst.py (аудит Judex, другий раунд, § 2, критерії приймання): порожнє vc, немає секрету,
недоступне cj, зник рік, підміна id за незмінної кількості, зникнення одного запису без дозволу, одночасне оновлення,
токен не переходить на інший хост. Після кожної відмови попередній стан сайту має лишитися повністю (той самий відбиток).

Автор: В'ячеслав Плескач. З 20.12.2026. Запуск з кореня репозиторію (без мережі, ~1–2 хв):
  python3 -I -m unittest discover -s tools -p "test_tekst.py"
Джерела — копії даних самого сайту (dani/), тож тест не потребує секретів.
"""
import contextlib, fcntl, hashlib, http.server, io, json, os, shutil, ssl, subprocess, sys, tempfile, threading, unittest, urllib.error, urllib.request

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def vidbytok(root, bez=()):
    h = hashlib.sha256()
    for top in ("dani", "tekst", "llms.txt", "sitemap.xml", "robots.txt"):
        p = os.path.join(root, top)
        fl = [p] if os.path.isfile(p) else sorted(os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs)
        for f in fl:
            if os.path.relpath(f, root).startswith(bez) and bez:
                continue
            h.update(os.path.relpath(f, root).encode()); h.update(open(f, "rb").read())
    return h.hexdigest()


class Tekst(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="judex-test-")
        cls.root = os.path.join(cls.tmp, "sait")
        os.makedirs(cls.root)
        for d in ("tools", "dani", "ua", "vpvs"):
            if os.path.isdir(os.path.join(KORIN, d)):
                shutil.copytree(os.path.join(KORIN, d), os.path.join(cls.root, d))
        cls.dzh = os.path.join(cls.tmp, "dzh")
        os.makedirs(cls.dzh)
        D = os.path.join(KORIN, "dani")
        for k in ("k", "d", "vs", "vc"):
            shutil.copy(os.path.join(D, f"{k}.json"), cls.dzh)
        ix = json.load(open(os.path.join(D, "vk", "index.json"), encoding="utf-8"))
        json.dump({"p": [x for y in ix["roky"] for x in json.load(open(os.path.join(D, "vk", f"{y}.json"), encoding="utf-8"))["p"]]},
                  open(os.path.join(cls.dzh, "vk.json"), "w", encoding="utf-8"), ensure_ascii=False)
        cj = json.load(open(os.path.join(D, "cj.json"), encoding="utf-8"))
        ix = json.load(open(os.path.join(D, "cj", "index.json"), encoding="utf-8"))
        cj["rishennia"] += [x for y in ix["roky"] for x in json.load(open(os.path.join(D, "cj", f"{y}.json"), encoding="utf-8"))["p"]]
        json.dump(cj, open(os.path.join(cls.dzh, "cj.json"), "w", encoding="utf-8"), ensure_ascii=False)
        r = cls.zapusk(cls.dzh)              # перша (добра) збірка — від неї рахуються відмови
        assert r.returncode == 0, r.stdout + r.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def zapusk(cls, dzh, env=None, dod=()):
        e = {k: v for k, v in os.environ.items() if not k.startswith("DZHERELA")}
        e.update(env or {})
        args = [sys.executable, "-I", os.path.join(cls.root, "tools", "tekst.py"), "--data-perevirky", "2026-12-20", *dod]
        if dzh:
            args += ["--dzherela", dzh]
        return subprocess.run(args, capture_output=True, text=True, env=e, timeout=600)

    def dzh_zminene(self, k, zmina):
        d = tempfile.mkdtemp(dir=self.tmp)
        for f in os.listdir(self.dzh):
            shutil.copy(os.path.join(self.dzh, f), d)
        p = os.path.join(d, f"{k}.json")
        x = json.load(open(p, encoding="utf-8"))
        zmina(x)
        if x is None:
            os.remove(p)
        else:
            json.dump(x, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        return d

    def vidmova(self, dzh, slovo, env=None):
        do = vidbytok(self.root)
        r = self.zapusk(dzh, env)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn(slovo, r.stdout + r.stderr)
        self.assertEqual(vidbytok(self.root), do, "попередній стан сайту змінився після відмови")

    def stan(self):
        return json.load(open(os.path.join(self.root, "dani", "stan.json"), encoding="utf-8"))["dzherela"]

    def test_1_porozhnie_vc(self):
        do = json.load(open(os.path.join(self.root, "dani", "vc.json"), encoding="utf-8"))
        d = self.dzh_zminene("vc", lambda x: x.update(vysnovky=[]))
        r = self.zapusk(d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.load(open(os.path.join(self.root, "dani", "vc.json"), encoding="utf-8")), do)
        self.assertEqual(self.stan()["vc"]["stan"], "попередня копія")
        self.zapusk(self.dzh)

    def test_2_nemaie_sekretu(self):
        self.vidmova(None, "DZHERELA")

    def test_3_nedostupne_cj(self):
        d = tempfile.mkdtemp(dir=self.tmp)
        for f in os.listdir(self.dzh):
            if f != "cj.json":
                shutil.copy(os.path.join(self.dzh, f), d)
        do = vidbytok(self.root)
        r = self.zapusk(d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.stan()["cj"]["stan"], "попередня копія")
        self.assertEqual(self.stan()["cj"]["ostannia_dobra"], "2026-12-20")
        self.zapusk(self.dzh)
        self.assertEqual(vidbytok(self.root), do)

    def test_4_znyk_rik(self):
        rik = sorted({r["date"][:4] for r in json.load(open(os.path.join(self.dzh, "k.json"), encoding="utf-8"))["rishennia"] if r.get("date")})[0]
        self.vidmova(self.dzh_zminene("k", lambda x: x.update(rishennia=[r for r in x["rishennia"] if not (r.get("date") or "").startswith(rik)])),
                     "зникли")

    def test_5_pidmina_id(self):
        def z(x):
            x["rishennia"][0]["id"] = x["rishennia"][0]["id"] + "-INSHYI"
        self.vidmova(self.dzh_zminene("d", z), "зникли записи")

    def test_6_znyk_odyn_zapys(self):
        self.vidmova(self.dzh_zminene("vs", lambda x: x["p"].pop()), "зникли записи")

    def test_6b_dozvolene_vyluchennia(self):
        def z(x):
            i = x["p"].pop()["i"]
            x.setdefault("meta", {})["vylucheno"] = [{"id": str(i), "prychyna": "дубль", "pohodzheno": "власник: погоджено 20.12.2026"}]
        r = self.zapusk(self.dzh_zminene("vs", z))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.zapusk(self.dzh)

    def test_6c_povtor_id(self):
        self.vidmova(self.dzh_zminene("k", lambda x: x["rishennia"].append(dict(x["rishennia"][0]))), "повтор id")

    def test_6d_vylucheno_lyshe_masyv_obiektiv(self):
        for v in ("ID", ["ID"], [{"id": "ID"}], [{"id": "ID", "prychyna": "x", "pohodzheno": "так"}] * 2):
            def z(x, v=v):
                i = x["p"].pop()["i"]
                x.setdefault("meta", {})["vylucheno"] = v if v != "ID" and v != ["ID"] else (str(i) if v == "ID" else [str(i)])
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    x["meta"]["vylucheno"] = [dict(q, id=str(i)) for q in v]
            self.vidmova(self.dzh_zminene("vs", z), "vylucheno")

    def test_6l_pohodzhennia_neodnoznachni_i_ni(self):
        """Раунд 5: false, «ні», пробіли, «так», true — не погодження; збірка відмовляє, сайт не змінюється."""
        for v in (False, "ні", "  ", "так", True, "власник, 20.12.2026", "власник: погоджено 32.12.2026"):
            def z(x, v=v):
                i = x["p"].pop()["i"]
                x.setdefault("meta", {})["vylucheno"] = [{"id": str(i), "prychyna": "дубль", "pohodzheno": v}]
            with self.subTest(pohodzheno=v):
                self.vidmova(self.dzh_zminene("vs", z), "vylucheno")

    def test_6m_testovyi_rezhym_ne_publikuie(self):
        """Раунд 5: у тестовому режимі непогоджене — попередження, але файли сайту не змінюються; неоднозначне — відмова."""
        def z(x):
            i = x["p"].pop()["i"]
            x.setdefault("meta", {})["vylucheno"] = [{"id": str(i), "prychyna": "дубль", "pohodzheno": False}]
        do = vidbytok(self.root)
        r = self.zapusk(self.dzh_zminene("vs", z), dod=("--test-bez-publikatsii",))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("публікацію заблоковано", r.stdout)
        self.assertEqual(vidbytok(self.root), do)
        def z2(x):
            i = x["p"].pop()["i"]
            x.setdefault("meta", {})["vylucheno"] = [{"id": str(i), "prychyna": "дубль", "pohodzheno": "ні"}]
        r = self.zapusk(self.dzh_zminene("vs", z2), dod=("--test-bez-publikatsii",))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(vidbytok(self.root), do)

    def test_6n_vypravleno_zviriaietsia_z_polem_i_znachenniamy(self):
        r0 = json.load(open(os.path.join(self.dzh, "k.json"), encoding="utf-8"))["rishennia"][0]
        i, bulo = str(r0.get("id")), r0.get("date")
        nova = bulo[:4] + ("-01-01" if bulo[5:] != "01-01" else "-12-31")       # той самий рік — роки не зникають
        def z(x, bulo_v=bulo, stalo_v=nova, pole="date"):
            x["rishennia"][0]["date"] = nova
            x.setdefault("meta", {})["vypravleno"] = [{"id": i, "prychyna": "описка", "pohodzheno": "власник: погоджено 20.12.2026",
                                                       "pole": pole, "bulo": bulo_v, "stalo": stalo_v}]
        self.vidmova(self.dzh_zminene("k", lambda x: z(x, stalo_v="2000-01-01")), "не відповідає зміні")
        self.vidmova(self.dzh_zminene("k", lambda x: z(x, bulo_v="2001-01-01")), "не відповідає зміні")
        self.vidmova(self.dzh_zminene("k", lambda x: z(x, pole="number")), "поза дозволом")
        do = vidbytok(self.root)
        r = self.zapusk(self.dzh_zminene("k", z))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # повернення до вихідного стану — теж лише з погодженим виправленням (nova → bulo)
        def nazad(x):
            x.setdefault("meta", {})["vypravleno"] = [{"id": i, "prychyna": "повернення", "pohodzheno": "власник: погоджено 20.12.2026",
                                                       "pole": "date", "bulo": nova, "stalo": bulo}]
        r = self.zapusk(self.dzh_zminene("k", nazad))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.zapusk(self.dzh)
        self.assertEqual(vidbytok(self.root), do)

    def test_6o_vylucheno_nazyvaie_chynnyi_zapys(self):
        def z(x):
            i = x["p"][0]["i"]
            x.setdefault("meta", {})["vylucheno"] = [{"id": str(i), "prychyna": "дубль", "pohodzheno": "власник: погоджено 20.12.2026"}]
        self.vidmova(self.dzh_zminene("vs", z), "чинні записи")

    def test_6e_inshyi_reikvizyt_toho_zh_id(self):
        def z(x):
            x["rishennia"][0]["date"] = "1999-01-01"
        self.vidmova(self.dzh_zminene("k", z), "незмінний реквізит")

    def test_6f_poshkodzhena_poperednia_kopiia(self):
        p = os.path.join(self.root, "dani", "vc.json")
        stare = open(p, "rb").read()
        try:
            open(p, "wb").write(stare[: len(stare) // 2])
            self.vidmova(self.dzh, "пошкоджена")
        finally:
            open(p, "wb").write(stare)

    def test_6g_nemaie_richnoho_faila_poperednoi_kopii(self):
        ix = json.load(open(os.path.join(self.root, "dani", "vk", "index.json"), encoding="utf-8"))
        f = os.path.join(self.root, "dani", "vk", f"{ix['roky'][0]}.json")
        stare = open(f, "rb").read()
        try:
            os.remove(f)
            self.vidmova(self.dzh, "є в індексі")
        finally:
            open(f, "wb").write(stare)

    def test_6h_zbii_posered_zaminy_vidnovliuie_vse(self):
        d = self.dzh_zminene("k", lambda x: x["rishennia"].append(dict(x["rishennia"][0], id="NOVYI-ZAPYS")))
        self.vidmova(d, "штучна помилка", env={"JUDEX_TEST_ZBII_ZAMINY": "3"})

    def test_6i_zminenyi_id_z_perenapravlenniam(self):
        """Раунд 3: джерело змінило id запису й дало meta.perenapravlennia — це не втрата: випуск проходить,
        стара адреса веде на чинний запис; перенаправлення на відсутній запис — відмова."""
        kopiia = os.path.join(self.tmp, "kopiia-6i")
        shutil.copytree(self.root, kopiia)
        try:
            zapys = {}
            def z(x, tsil=None):
                r = x["rishennia"][0]
                zapys["stary"] = r["id"]
                r["id"] = "TEST-NOVYI:" + r["id"]
                x.setdefault("meta", {})["perenapravlennia"] = {zapys["stary"]: tsil or r["id"]}
            self.vidmova(self.dzh_zminene("d", lambda x: z(x, "NEMAIE")), "перенаправлення на відсутній запис")
            r = self.zapusk(self.dzh_zminene("d", z))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            stari = [f for f in os.listdir(os.path.join(self.root, "tekst", "d", "r"))]
            self.assertTrue(stari, "немає сторінки-перенаправлення вкладки d")
        finally:
            shutil.rmtree(self.root)
            shutil.move(kopiia, self.root)

    def test_6j_pd_u_vyhodi_ua(self):
        """Раунд 3: повне ім'я в записі української вкладки → відмова до заміни файлів, діагностика без фрагмента."""
        p = os.path.join(self.root, "ua", "dani.json")
        if not os.path.exists(p):
            self.skipTest("немає ua/dani.json")
        kopiia = open(p, "rb").read()
        per = os.path.join(self.root, "ua", "perenapravlennia.json")
        saved = open(per, "rb").read() if os.path.isfile(per) else None
        try:
            x = json.load(open(p, encoding="utf-8"))
            # У тимчасовій копії старого одиночного JSON перевіряємо саме ПД.
            # Не змінюємо чинну пару, не прибираємо маркер тестового випуску.
            if saved is None:
                self.assertNotIn("judex_origin", x["meta"])
                self.assertNotIn("judex_test_only", x["meta"])
                origin = {"mode": "production", "dubli": "1" * 64, "vypravlennia": "2" * 64}
                x["meta"]["judex_origin"] = origin
                with open(per, "x", encoding="utf-8") as out:
                    json.dump({"meta": {"judex_origin": origin, "onovleno": x["meta"]["onovleno"]},
                               "perenapravlennia": {}}, out)
            x["rishennia"][0]["t"] = (x["rishennia"][0].get("t") or "") + " Суддя Вигаданенко Тестовий Перевіркович."
            json.dump(x, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            do = vidbytok(self.root)
            r = self.zapusk(self.dzh)
            self.assertNotEqual(r.returncode, 0, r.stdout)
            self.assertIn("Персональні дані в сформованих файлах", r.stdout + r.stderr)
            self.assertNotIn("Вигаданенко", r.stdout + r.stderr)
            self.assertEqual(vidbytok(self.root), do, "сайт змінено попри персональні дані")
        finally:
            with open(p, "wb") as out:
                out.write(kopiia)
            if saved is None and os.path.isfile(per):
                os.remove(per)
            elif saved is not None:
                self.assertEqual(open(per, "rb").read(), saved)

    def test_6k_poriadok_vkhodu_ne_vplyvaie(self):
        """Раунд 3, № 27: переставлений вхід (записи k, vs, vk у зворотному порядку) дає ті самі сторінки, CSV, sitemap і llms.txt."""
        def obernuty(x):
            for kl in ("rishennia", "p"):
                if isinstance(x.get(kl), list):
                    x[kl] = x[kl][::-1]
        d = self.dzh_zminene("k", obernuty)
        for k in ("vs", "vk"):
            p = os.path.join(d, f"{k}.json"); x = json.load(open(p, encoding="utf-8")); obernuty(x)
            json.dump(x, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        bez_kopii = lambda: vidbytok(self.root, bez=("dani/k.json", "dani/vs.json", "dani/vk/"))
        do = bez_kopii()
        r = self.zapusk(d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # копії джерел dani/*.json зберігають порядок джерела; сторінки, CSV, sitemap, llms.txt — ні від нього не залежать
        self.assertEqual(bez_kopii(), do, "інший порядок входу змінив сторінки чи таблиці")
        self.zapusk(self.dzh)

    def test_7_odnochasne_onovlennia(self):
        lock = os.path.join(tempfile.gettempdir(), "judex-tekst.lock")
        with open(lock, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.vidmova(self.dzh, "вже триває")

    def test_8_token_ne_perekhodyt_na_inshyi_khost(self):
        pryishlo = {}

        class B(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                pryishlo["auth"] = self.headers.get("Authorization")
                self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
            def log_message(self, *a): pass

        sb = http.server.HTTPServer(("127.0.0.1", 0), B)
        portb = sb.server_address[1]

        class A(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                pryishlo["auth_a"] = self.headers.get("Authorization")
                self.send_response(302); self.send_header("Location", f"http://localhost:{portb}/x"); self.end_headers()
            def log_message(self, *a): pass

        sa = http.server.HTTPServer(("127.0.0.1", 0), A)
        for s in (sa, sb):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        sys.path.insert(0, os.path.join(self.root, "tools"))
        import tekst
        req = urllib.request.Request(f"http://127.0.0.1:{sa.server_address[1]}/", headers={"Authorization": "Bearer T"})
        tekst.OPENER.open(req, timeout=10).read()
        sa.shutdown(); sb.shutdown()
        self.assertEqual(pryishlo["auth_a"], "Bearer T")
        self.assertIsNone(pryishlo["auth"])
        self.assertFalse(tekst.dozvolena_adresa_tokena("http://raw.githubusercontent.com/x"))   # лише HTTPS
        self.assertTrue(tekst.dozvolena_adresa_tokena("https://raw.githubusercontent.com/x"))

        class Znyzh(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302); self.send_header("Location", "http://127.0.0.1:1/x"); self.end_headers()
            def log_message(self, *a): pass
        # з HTTPS на HTTP — заборонено: перевірка обробника напряму (локального HTTPS-сервера в тесті немає)
        h = tekst.BezTokenaNaInshyiKhost()
        req = urllib.request.Request("https://example.org/a", headers={"Authorization": "Bearer T"})
        with self.assertRaises(urllib.error.HTTPError):
            h.redirect_request(req, None, 302, "Found", {}, "http://example.org/b")
        new = h.redirect_request(req, None, 302, "Found", {}, "https://other.example.org/b")
        self.assertNotIn("Authorization", dict(new.header_items()))
        os.environ["DZHERELA_TOKEN_HOSTY"] = "example.org"
        self.assertNotIn("127.0.0.1", tekst.token_hosty())
        del os.environ["DZHERELA_TOKEN_HOSTY"]

    def test_9_povtorni_sproby(self):
        """№ 458: тимчасова помилка джерела повторюється до трьох разів, постійна — ні; адреси в повідомленнях немає."""
        sys.path.insert(0, os.path.join(self.root, "tools"))
        import tekst
        plan, zapyty = [], []

        class S(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                zapyty.append(self.path)
                x = plan.pop(0)
                if x == "obryv":                       # з'єднання закрито без відповіді
                    self.close_connection = True
                    return
                self.send_response(200 if x in ("ok", "ne_json", "korotko") else x)
                if x == "korotko":                     # обіцяно більше, ніж надіслано
                    self.send_header("Content-Length", "99")
                self.end_headers()
                self.wfile.write({"ne_json": b"<html>", "korotko": b"{"}.get(x, b'{"p": 1}'))
            def log_message(self, *a): pass

        s = http.server.HTTPServer(("127.0.0.1", 0), S)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        adresa = f"http://127.0.0.1:{s.server_address[1]}/taiemna-adresa"
        stari = tekst.PAUZY, os.environ.get("DZHERELA")
        tekst.PAUZY = (0, 0)
        os.environ["DZHERELA"] = json.dumps({"vs": adresa})

        def sproba(*vidpovidi, opt=False):
            """(результат або текст зупинки, кількість запитів, виведене)"""
            plan[:] = vidpovidi; zapyty.clear()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                try:
                    r = tekst.get(None, "vs", opt=opt)
                except SystemExit as e:
                    r = str(e)
            self.assertNotIn("taiemna", f"{r}{out.getvalue()}")
            self.assertNotIn("127.0.0.1", f"{r}{out.getvalue()}")
            return r, len(zapyty), out.getvalue()
        try:
            for x in (429, 500, 502, 503, 504, "obryv", "korotko"):
                with self.subTest(x):
                    r, n, _ = sproba(x, "ok")
                    self.assertEqual((r, n), ({"p": 1}, 2))
            self.assertEqual(sproba("ok")[1:], (1, ""))
            r, n, out = sproba(503, 503, "ok")
            self.assertEqual((r, n, out.count("::warning::")), ({"p": 1}, 3, 2))
            r, n, _ = sproba(503, 502, 500)            # три невдачі — зупинка з останнім кодом
            self.assertEqual(n, 3); self.assertIn("HTTPError 500", r)
            for x in (401, 403, 404):                  # постійні — без повтору
                with self.subTest(x):
                    r, n, _ = sproba(x)
                    self.assertEqual(n, 1); self.assertIn(f"HTTPError {x}", r)
            r, n, _ = sproba("ne_json")
            self.assertEqual(n, 1); self.assertIn("JSONDecodeError", r)
            r, n, out = sproba(503, 503, 503, opt=True)   # необов'язкове джерело — попередня копія
            self.assertEqual((r, n), (None, 3)); self.assertIn("лишаю попередню копію", out)
            mezha, tekst.MEZHA_SPROB = tekst.MEZHA_SPROB, -1
            try:
                self.assertEqual(sproba(503)[1], 1)    # час вичерпано — без повтору
            finally:
                tekst.MEZHA_SPROB = mezha
        finally:
            tekst.PAUZY = stari[0]
            os.environ.pop("DZHERELA", None) if stari[1] is None else os.environ.update(DZHERELA=stari[1])
            s.shutdown(); s.server_close()
        self.assertFalse(tekst.tymchasova(urllib.error.URLError(ssl.SSLCertVerificationError())))
        self.assertTrue(tekst.tymchasova(urllib.error.URLError(ConnectionRefusedError())))
        self.assertTrue(tekst.tymchasova(TimeoutError()))


if __name__ == "__main__":
    unittest.main()

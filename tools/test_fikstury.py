#!/usr/bin/env python3
"""Збірка текстової версії на мінімальних знеособлених фікстурах (аудит Judex, раунд 5) — без дерева даних сайту.

Автор: В'ячеслав Плескач. З 20.12.2026. tools/fikstury/dzherela — синтетичні джерела k, d, vs, vk, vc, cj (структура
полів — як у даних сайту, усі тексти, назви й адреси замінено); tools/fikstury/sait — українська вкладка, дайджест і
таблиця перенаправлень. Перевіряє: перша збірка без попередньої копії; кваліфікація за стадіями (kv і kvnr того самого
пункту, kvnv, kvnn) на сторінці запису (HTML), у CSV і в описі полів; сторінка-перенаправлення; дві збірки — той
самий відбиток; тестовий режим не змінює файлів; пошук вкладки (tabs.js, Node — якщо є) знаходить запис за пунктом
відкриття, а не за пунктом, щодо якого ознак не встановлено.
  python3 -I -m unittest discover -s tools -p "test_fikstury.py"
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile, unittest

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = os.path.join(KORIN, "tools", "fikstury")


def vidbytok(root):
    h = hashlib.sha256()
    for top in ("dani", "tekst", "llms.txt", "sitemap.xml", "robots.txt"):
        p = os.path.join(root, top)
        fl = [p] if os.path.isfile(p) else sorted(os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs)
        for f in fl:
            h.update(os.path.relpath(f, root).encode()); h.update(open(f, "rb").read())
    return h.hexdigest()


class Fikstury(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="judex-fikst-")
        cls.root = os.path.join(cls.tmp, "sait")
        shutil.copytree(os.path.join(KORIN, "tools"), os.path.join(cls.root, "tools"), ignore=shutil.ignore_patterns("fikstury"))
        for d in ("ua", "vpvs"):
            shutil.copytree(os.path.join(F, "sait", d), os.path.join(cls.root, d))
        cls.r1 = cls.zapusk()
        cls.v1 = vidbytok(cls.root)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def zapusk(cls, *dod):
        e = {k: v for k, v in os.environ.items() if not k.startswith("DZHERELA")}
        return subprocess.run([sys.executable, "-I", os.path.join(cls.root, "tools", "tekst.py"), "--data-perevirky", "2026-12-20",
                               "--dzherela", os.path.join(F, "dzherela"), *dod], capture_output=True, text=True, env=e, timeout=300)

    def chytaty(self, rel):
        return open(os.path.join(self.root, rel), encoding="utf-8-sig").read()

    def test_1_persha_zbirka(self):
        self.assertEqual(self.r1.returncode, 0, self.r1.stdout + self.r1.stderr)

    def test_2_stadii_html(self):
        import glob
        st = [p for p in glob.glob(os.path.join(self.root, "tekst", "ua", "r", "*.html")) if "1-1" in os.path.basename(p) and "15-20" in p]
        html = "".join(open(p, encoding="utf-8").read() for p in st)
        self.assertIn("Підстава відкриття справи", html)
        self.assertIn("Після розгляду ознак не встановлено", html)
        allp = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(self.root, "tekst", "ua", "r", "*.html")))
        self.assertIn("У відкритті справи відмовлено", allp)
        self.assertIn("Ознак не встановлено (стадію не визначено)", allp)

    def test_3_stadii_csv_i_opys(self):
        csvs = [f for f in os.listdir(os.path.join(self.root, "dani", "csv")) if f.startswith("ua")]
        t = "".join(self.chytaty(os.path.join("dani", "csv", f)) for f in csvs)
        for s in ("Після розгляду ознак не встановлено", "У відкритті справи відмовлено", "стадію не визначено"):
            self.assertIn(s, t)
        opys = self.chytaty(os.path.join("tekst", "dani.html"))
        for k in ("kvnv", "kvnr", "kvnn"):
            self.assertIn(f"<dt>{k}</dt>", opys)

    def test_3a_vrr(self):
        """Дата раніше оприлюднених вступної та резолютивної частин — у текстовій версії, CSV і описі полів (26.12.2026)."""
        t = ""
        for d, _, fs in os.walk(os.path.join(self.root, "tekst", "vs")):
            t += "".join(open(os.path.join(d, f), encoding="utf-8").read() for f in fs if f.endswith(".html"))
        self.assertIn("Вступну та резолютивну частини оприлюднено", t)
        self.assertIn("01.12.2026", t)
        self.assertIn("<dt>vrr</dt>", self.chytaty(os.path.join("tekst", "dani.html")))

    def test_3b_pereklad_cj(self):
        """Суд ЄС: переклад — у записі, оригінал перекладеної резолютивної частини — окремим файлом за рік; без перекладу — у записі."""
        x = {r["id"]: r for r in json.loads(self.chytaty("dani/cj.json"))["rishennia"]}
        self.assertEqual(x["SYN-cj-0"]["ru"], "Синтетичний переклад ru 0")
        self.assertNotIn("r", x["SYN-cj-0"])
        self.assertEqual(json.loads(self.chytaty("dani/cj/oryhinal/2024.json")), {"SYN-cj-0": "Синтетичний текст r 0"})
        self.assertEqual(x["SYN-cj-1"]["r"], "Синтетичний текст r 1")
        t = os.path.join(self.root, "tekst", "cj", "chas")           # поділ на роки чи місяці залежить від кількості записів
        h = "".join(self.chytaty(os.path.join("tekst", "cj", "chas", f)) for f in sorted(os.listdir(t)))
        for t in ("Синтетичний переклад nu 0", "Синтетичний текст n 0", "Синтетичний переклад wu 0", "Синтетичний суд zs 0", "Синтетичний текст r 0"):
            self.assertIn(t, h)

    def test_4_perenapravlennia(self):
        self.assertTrue(any("9" in f for f in os.listdir(os.path.join(self.root, "tekst", "ua", "r")) if "15-20" in f))

    def test_5_druha_zbirka_toi_samyi_vidbytok(self):
        r = self.zapusk()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(vidbytok(self.root), self.v1)

    def test_6_testovyi_rezhym_ne_zminiuie(self):
        r = self.zapusk("--test-bez-publikatsii")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(vidbytok(self.root), self.v1)

    @unittest.skipUnless(shutil.which("node"), "Node.js немає")
    def test_7_poshuk_tabs_js(self):
        r = subprocess.run(["node", os.path.join(F, "poshuk_ua.js"), os.path.join(KORIN, "tools", "hub", "tabs.js"),
                            os.path.join(KORIN, "tools", "hub", "engine.js"), os.path.join(F, "sait", "ua", "dani.json")],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        t = json.loads(r.stdout)
        self.assertIn("п. 3", t["1дп:1/1дп/15-20"])            # пункт відкриття — шукається
        self.assertNotIn("п. 4", t["2дп:3/2дп/15-21"])         # «ознак не встановлено» — не підстава для пошуку за пунктом
        self.assertNotIn("п. 4", t["ВРП:2/0/15-20"])

    @unittest.skipUnless(shutil.which("node"), "Node.js немає")
    def test_8_poshuk_za_nomerom_spravy(self):
        """Вкладка «Практика Верховного Суду»: запис знаходиться за номером справи й провадження (26.12.2026)."""
        r = subprocess.run(["node", os.path.join(F, "poshuk_ua.js"), os.path.join(KORIN, "tools", "hub", "tabs.js"),
                            os.path.join(KORIN, "tools", "hub", "engine.js"), os.path.join(F, "sait", "vpvs", "dajdzhest.json"), "TAB_VS"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        t = json.loads(r.stdout)["dg1"]
        self.assertIn("SYN/1/26", t)
        self.assertIn("SYN-1", t)
        self.assertNotIn("undefined", t)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Перелік змін випуску (tools/pages_zminy.py) — тести на синтетичних знеособлених даних; мережа не потрібна.

Автор: В'ячеслав Плескач. З 28.12.2026.
  python3 -I -m unittest discover -s tools -p "test_zminy.py"
"""
import copy, json, os, runpy, subprocess, sys, tempfile, unittest

SKRYPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages_zminy.py")
M = runpy.run_path(SKRYPT)
DANI = {
    "index.html": "<html>", "tools/a.py": "1", "README.md": "r",
    "dani/k.json": {"rishennia": [{"id": "A", "date": "2026-01-01", "number": "N1", "country": "Литва", "title_uk": "т"}]},
    "dani/d.json": {"rishennia": [{"id": "D1", "date": "2026-01-02", "number": "J-1", "jurisdiction": "США", "judge": "ПРІЗВИЩЕ"}]},
    "dani/vs.json": {"p": [{"i": i, "d": "2026-01-03", "ms": f"1/{i}/26", "s": "Велика Палата"} for i in range(3)]},
    "dani/vk/index.json": {"roky": ["2025"]}, "dani/vk/2025.json": {"p": [{"i": 9, "d": "2025-05-05", "ms": "9/9/25", "s": "Перша палата"}]},
    "dani/cj.json": {"rishennia": [{"id": "C1", "d": "2026-02-02", "s": "C-1/26", "ru": "укр"}]},
    "dani/cj/index.json": {"roky": ["2010"]}, "dani/cj/2010.json": {"p": [{"id": "C0", "d": "2010-01-01", "s": "C-0/10"}]},
    "dani/cj/oryhinal/2026.json": {"C1": "orig"},
    "ua/dani.json": {"rishennia": [{"id": "U1", "d": "2026-03-03", "n": "1/1дп/15-26", "o": "1дп"}]}, "ua/dodatky.json": {"U1": {"kv": ["1"]}},
    "vpvs/dajdzhest.json": {"p": [{"i": "dg1", "d": "2026-04-04", "ms": "2/2/26", "s": "Велика Палата"}]},
    "dani/stan.json": {"dzherela": {"k": {"stan": "оновлено", "ostannia_dobra": "2026-12-28"}}},
}


class Zminy(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.d = copy.deepcopy(DANI)

    def teka(self, nazva, d):
        for f, v in d.items():
            p = os.path.join(self.t.name, nazva, f); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as o:
                o.write(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
        return os.path.join(self.t.name, nazva)

    def zvit(self):
        return M["skladaty"](self.teka("a", DANI), self.teka("b", self.d), "vypusk-1-1")

    def test_bez_zmin(self):
        z = self.zvit()
        self.assertIn("Записи вкладок ті самі", z); self.assertIn("сторінка сайту та сама", z); self.assertNotIn("⚠", z)
        self.assertIn("| Практика Суду ЄС | 2 | 2 | — | — | — |", z)

    def test_dodano_zmineno_vylucheno(self):
        r = self.d["dani/vs.json"]["p"]; r.pop(0); r[0]["s"] = "Об'єднана палата"; r.append({"i": 7, "d": "2026-12-01", "ms": "7/7/26", "s": "Велика Палата"})
        z = self.zvit()
        self.assertIn("| Практика Верховного Суду | 3 | 3 | 1 | 1 | **1** |", z)
        self.assertIn("«Практика Верховного Суду»: вилучено записів — 1", z)
        self.assertIn("- 2026-12-01, 7/7/26, Велика Палата", z); self.assertNotIn("Записи вкладок ті самі", z)

    def test_dodatky_arkhiv_oryhinal(self):
        self.d["ua/dodatky.json"]["U1"] = {"kv": ["2"]}; self.d["dani/cj/2010.json"]["p"][0]["h"] = ["x"]; self.d["dani/cj/oryhinal/2026.json"]["C1"] = "інше"
        z = self.zvit()
        self.assertIn("| Українська дисциплінарна практика | 1 | 1 | — | 1 | — |", z)
        self.assertIn("| Практика Суду ЄС | 2 | 2 | — | 2 | — |", z); self.assertIn("резолютивна частина — 1", z)

    def test_kod(self):
        self.d["index.html"] = "<html >"; self.d["tools/b.py"] = "2"
        z = self.zvit(); self.assertIn("**змінено** сторінку", z); self.assertIn("tools/b.py", z)

    def test_prizvyshcha_ne_vyvodyatsia(self):
        self.d["dani/d.json"]["rishennia"][0]["judge"] = "ІНШЕ-ПРІЗВИЩЕ"
        z = self.zvit(); self.assertIn("| Зарубіжна дисциплінарна практика | 1 | 1 | — | 1 | — |", z); self.assertNotIn("ПРІЗВИЩЕ", z)

    def test_dzherelo_ne_vidpovilo(self):
        self.d["dani/stan.json"]["dzherela"]["vc"] = {"stan": "попередня копія", "ostannia_dobra": "2026-12-20"}
        z = self.zvit(); self.assertIn("«Висновки Венеційської комісії»: джерело не відповіло", z); self.assertIn("2026-12-20", z)

    def test_poshkodzhena_vkladka_ne_khovaie_reshty(self):
        self.d["dani/k.json"] = "{"; self.d["dani/vs.json"]["p"].append(dict(self.d["dani/vs.json"]["p"][0]))
        z = self.zvit()
        self.assertIn("«Зарубіжна конституційна практика» не вдалося порівняти", z); self.assertIn("«Практика Верховного Суду» не вдалося", z)
        self.assertIn("| Практика Суду ЄС | 2 | 2 |", z); self.assertNotIn("Записи вкладок ті самі", z)

    def test_nova_i_znykla_vkladka(self):
        self.d["dani/vc.json"] = {"vysnovky": [{"id": "V", "date": "2026-01-01", "ref": "CDL(1)", "kraina": "X"}]}; del self.d["vpvs/dajdzhest.json"]
        z = self.zvit()
        self.assertIn("| Висновки Венеційської комісії | 0 | 1 | 1 | — | — |", z); self.assertIn("дайджест ВП ВС»: вилучено записів — 1", z)

    def test_rozmitka(self):
        self.d["dani/k.json"]["rishennia"].append({"id": "B", "date": "2026-02-02", "number": "</details><img src=x>\n# [a](b)", "country": "Y"})
        z = self.zvit(); self.assertNotRegex(z, r"(?<!\\)<(img|/details><img)"); self.assertIn("\\<img", z); self.assertNotIn("\n# ", z)

    def test_zapusk_kod_0_i_teky_ne_zmineno(self):
        a, b, s = self.teka("a", DANI), self.teka("b", self.d), os.path.join(self.t.name, "s.md")
        do = M["heshi"](self.t.name, "a", "b")
        env = {**os.environ, "GITHUB_STEP_SUMMARY": s}
        for args, tekst in (((a, b), "| Вкладка |"), ((a, b + "-nema"), "вилучено записів")):
            r = subprocess.run([sys.executable, "-I", SKRYPT, "--baza", args[0], "--artefakt", args[1]], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr); self.assertIn(tekst, r.stdout)
        self.assertEqual(M["heshi"](self.t.name, "a", "b"), do)
        with open(s, encoding="utf-8") as f:
            self.assertEqual(f.read().count("## Що змінить цей випуск"), 2)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Погодження вилучень і виправлень у tools/tekst.py (аудит Judex, раунд 5) — швидкі тести без дерева даних сайту.

Автор: В'ячеслав Плескач. З 20.12.2026. Синтетичні знеособлені записи; мережа й секрети не потрібні.
  python3 -I -m unittest discover -s tools -p "test_pohodzhennia.py"
"""
import os, runpy, unittest

T = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tekst.py"))
perevirka = T["perevirka_dzherela"]
G = perevirka.__globals__
OK = "власник: погоджено 20.12.2026"


def dzh(ids, **meta):
    return {"rishennia": [{"id": i, "date": "2020-02-02", "number": f"N{i}"} for i in ids], "meta": meta}


class Format(unittest.TestCase):
    def test_stany(self):
        s = T["stan_pohodzhennia"]
        self.assertEqual(s(OK), "так")
        self.assertEqual(s(OK + " (0773cf2)"), "так")
        for v in (None, False, "", "   "):
            self.assertEqual(s(v), "ні", v)
        for v in ("ні", "так", True, 1, "true", "власник, 20.12.2026", "власник: погоджено 31.02.2026",
                  OK + " ні", "власник: не погоджено 20.12.2026", ["так"]):
            self.assertEqual(s(v), "неоднозначно", v)


class Vylucheno(unittest.TestCase):
    def setUp(self):
        G["TEST_BEZ_PUBLIKATSII"] = False; G["POPEREDZHENNIA"].clear()

    def tearDown(self):
        G["TEST_BEZ_PUBLIKATSII"] = False; G["POPEREDZHENNIA"].clear()

    def test_pohodzheno(self):
        self.assertEqual(perevirka("k", dzh("B", vylucheno=[{"id": "A", "prychyna": "дубль", "pohodzheno": OK}]), dzh("AB")), [])

    def test_ne_pohodzheno_i_neodnoznachne(self):
        for v in (False, "ні", "  ", "так", True):
            with self.subTest(v=v):
                p = perevirka("k", dzh("B", vylucheno=[{"id": "A", "prychyna": "дубль", "pohodzheno": v}]), dzh("AB"))
                self.assertTrue(any("зникли записи" in x for x in p), p)

    def test_testovyi_rezhym(self):
        G["TEST_BEZ_PUBLIKATSII"] = True
        p = perevirka("k", dzh("B", vylucheno=[{"id": "A", "prychyna": "дубль", "pohodzheno": False}]), dzh("AB"))
        self.assertEqual(p, [])
        self.assertTrue(G["POPEREDZHENNIA"])
        p = perevirka("k", dzh("B", vylucheno=[{"id": "A", "prychyna": "дубль", "pohodzheno": "ні"}]), dzh("AB"))
        self.assertTrue(any("неоднозначне" in x for x in p))   # неоднозначне — відмова і в тестовому режимі

    def test_vylucheno_chynnyi(self):
        p = perevirka("k", dzh("AB", vylucheno=[{"id": "A", "prychyna": "дубль", "pohodzheno": OK}]), dzh("AB"))
        self.assertTrue(any("чинні записи" in x for x in p))


class Vypravleno(unittest.TestCase):
    def nove(self, pole="date", bulo="2020-02-02", stalo="2021-03-03", zmina=("date", "2021-03-03")):
        x = dzh("AB", vypravleno=[{"id": "A", "prychyna": "описка", "pohodzheno": OK, "pole": pole, "bulo": bulo, "stalo": stalo}])
        x["rishennia"][0][zmina[0]] = zmina[1]
        return x

    def test_vidpovidaie(self):
        self.assertEqual(perevirka("k", self.nove(), dzh("AB")), [])

    def test_inshe_nove_znachennia(self):
        self.assertTrue(any("не відповідає" in x for x in perevirka("k", self.nove(stalo="2022-01-01"), dzh("AB"))))

    def test_inshe_stare_znachennia(self):
        self.assertTrue(any("не відповідає" in x for x in perevirka("k", self.nove(bulo="2019-01-01"), dzh("AB"))))

    def test_inshe_pole(self):
        p = perevirka("k", self.nove(pole="number", bulo="NA", stalo="NA"), dzh("AB"))
        self.assertTrue(any("поза дозволом" in x for x in p), p)

    def test_bez_bulo_stalo(self):
        x = dzh("AB", vypravleno=[{"id": "A", "prychyna": "описка", "pohodzheno": OK, "pole": "date"}])
        self.assertTrue(any("bulo і stalo" in q for q in perevirka("k", x, dzh("AB"))))


if __name__ == "__main__":
    unittest.main()

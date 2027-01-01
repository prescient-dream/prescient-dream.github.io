#!/usr/bin/env python3
"""Причини зупинки «Публікації через С5» у журналі (tools/pages_vorota.py, tools/tekst.py; реєстр пропозицій, № 577).

Автор: В'ячеслав Плескач. З 01.01.2027. Без мережі й секретів, дані синтетичні.
  python3 -I -m unittest discover -s tools -p "test_vorota.py"
"""
import os, runpy, unittest

TUT = os.path.dirname(os.path.abspath(__file__))
V = runpy.run_path(os.path.join(TUT, "pages_vorota.py"))
T = runpy.run_path(os.path.join(TUT, "tekst.py"))
prychyny, perelik = V["prychyny_tekst"], T["perelik_prychyn"]
POCHATOK = "Дані джерел не пройшли перевірку — сайт не змінено, лишається попередня версія: "


class Prychyny(unittest.TestCase):
    def test_usi_prychyny_povnistiu(self):
        p = ["«vs»: змінено незмінний реквізит ['d'] запису 1 без meta.vypravleno"] + \
            [f"«vk»: змінено незмінний реквізит ['d'] запису {i} без meta.vypravleno" for i in range(2, 31)]
        r = prychyny("попередження\n" + POCHATOK + perelik(p) + "\n").splitlines()
        self.assertEqual(r[0], POCHATOK + "причин — 30")
        self.assertEqual(r[1:], ["  – " + x for x in p])

    def test_mezhi_zhurnalu(self):
        r = prychyny(POCHATOK + perelik(["а" * 1000] + ["б"] * 149)).splitlines()
        self.assertEqual(len(r), 1 + V["SKILKY"] + 1)
        self.assertTrue(r[1].endswith("(обрізано)") and len(r[1]) < V["DOVZHYNA"] + 20)
        self.assertEqual(r[-1], "  … і ще 50")

    def test_perenesennia_riadka_v_danykh_ne_daie_komandy_actions(self):
        r = prychyny(POCHATOK + perelik(["запис X\n::error::підміна\r\n  – чуже"]))
        self.assertEqual(len(r.splitlines()), 2)
        self.assertFalse(any(x.startswith("::") for x in r.splitlines()))

    def test_insha_pomylka_lyshe_ostannii_riadok(self):
        self.assertEqual(prychyny("Traceback\n  File x\nKeyError: " + "я" * 500), ("KeyError: " + "я" * 500)[:160])
        self.assertEqual(prychyny(""), "?")
        self.assertEqual(prychyny("  – сирітський рядок"), "– сирітський рядок")


if __name__ == "__main__":
    unittest.main()

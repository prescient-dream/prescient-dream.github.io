// Пошуковий текст записів української вкладки (TAB_UA.text з tools/hub/tabs.js) поза браузером — для test_fikstury.py.
// Автор: В'ячеслав Плескач. node poshuk_ua.js <tabs.js> <engine.js> <ua/dani.json> [TAB_VS] → JSON {id: текст}; з 26.12.2026 —
// й інша вкладка за назвою (для TAB_VS дані — {p: […]}, ключ запису — i)
const fs = require("fs");
const [tabs, engine, dani, vkladka = "TAB_UA"] = process.argv.slice(2);
// з engine.js — лише чисті допоміжні визначення верхнього рівня, потрібні tabs.js під час завантаження
const pre = fs.readFileSync(engine, "utf8").split("\n").filter(l => /^const (esc|num|plural|n[A-Z][a-z]*) =/.test(l)).join("\n");
const stub = {querySelector: () => null, querySelectorAll: () => [], addEventListener: () => {}, getElementById: () => null,
              createElement: () => ({}), documentElement: {dataset: {}}, body: {}};
const fn = new Function("window", "document", "localStorage", "location", "history",
                        pre + "\n" + fs.readFileSync(tabs, "utf8") + "\n;return {TAB_UA, TAB_VS};");
const VKLADKY = fn({addEventListener: () => {}}, stub, {getItem: () => null, setItem: () => {}}, {hash: ""}, {replaceState: () => {}});
const d = JSON.parse(fs.readFileSync(dani, "utf8"));
const T = VKLADKY[vkladka];
T.M = d.meta || {}; if (vkladka === "TAB_UA") T.STARI = T.STARI || {};
const out = {};
for (const r of d.rishennia || d.p) out[r.id || r.i] = T.text(r);
console.log(JSON.stringify(out));

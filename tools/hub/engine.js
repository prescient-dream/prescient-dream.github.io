/* ================= Спільний механізм вкладок ================= */

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const fmt = d => d ? String(d).slice(0, 10).split("-").reverse().join(".") : "—";
const num = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
const plural = (n, one, few, many) => { const a = n % 10, b = n % 100; return a === 1 && b !== 11 ? one : a >= 2 && a <= 4 && (b < 12 || b > 14) ? few : many; };
const nRish = n => `${num(n)} ${plural(n, "рішення", "рішення", "рішень")}`;
const nPoz = n => `${num(n)} ${plural(n, "позиція", "позиції", "позицій")}`;
const nDok = n => `${num(n)} ${plural(n, "документ", "документи", "документів")}`;
const LS = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } };
const debounce = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };

/* ---------- найближче оновлення (за розкладом запланованих завдань, час київський) ---------- */
function kyivNow() { const s = new Date().toLocaleString("en-US", {timeZone: "Europe/Kyiv"}); return new Date(s); }
function nextWeekly(days, h, m) {
  const now = kyivNow();
  for (let i = 0; i < 8; i++) {
    const d = new Date(now); d.setDate(now.getDate() + i); d.setHours(h, m, 0, 0);
    if (days.includes(d.getDay()) && d > now) return d;
  }
}
/* щомісячні дані, які сайт показує найближчим понеділковим випуском після дня day */
function nextMondayAfter(day, h, m) {
  const now = kyivNow();
  for (let k = 0; k < 3; k++) {
    const d = new Date(now.getFullYear(), now.getMonth() + k, day + 1, h, m);
    while (d.getDay() !== 1) d.setDate(d.getDate() + 1);
    if (d > now) return d;
  }
}
const DN = ["неділя", "понеділок", "вівторок", "середа", "четвер", "п'ятниця", "субота"];
const fmtNext = d => d ? `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()} (${DN[d.getDay()]})` : "";

/* ---------- пошук: усі слова; * — будь-яке закінчення ---------- */
function pats(q) {
  return (q || "").trim().split(/\s+/).filter(Boolean).map(t => {
    const st = t.endsWith("*"); t = t.replace(/\*+$/, "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return t ? new RegExp(st ? t + "[\\p{L}\\d'’ʼ-]*" : t, "iu") : null;
  }).filter(Boolean);
}
function hlp(s, ps) {
  s = esc(s || "");
  if (!ps || !ps.length) return s;
  const re = new RegExp(ps.map(p => p.source).join("|"), "giu");
  return s.replace(re, m => "<mark>" + m + "</mark>");
}

/* ---------- адреса сторінки запису в текстовій версії (те саме правило — у tools/tekst.py: slug) ---------- */
function fnv(str) { let h = 0x811c9dc5; for (const b of new TextEncoder().encode(str)) h = Math.imul(h ^ b, 0x01000193) >>> 0; return h.toString(16).padStart(8, "0"); }
function slug(id) {
  id = String(id); let s = id.toLowerCase().replace(/[^a-z0-9]/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, "");
  if (/[^\x00-\x7f]/.test(id) || s.length > 80 || !s) s = (s ? s.slice(0, 60).replace(/-+$/, "") + "-" : "") + fnv(id);
  return s;
}
const recUrl = (T, id) => T.perm ? T.perm(id) : location.origin + "/tekst/" + T.key + "/r/" + slug(id) + ".html";

/* ---------- копіювання ---------- */
function copyText(t, btn) {
  const done = () => { const o = btn.textContent; btn.textContent = "Скопійовано"; btn.classList.add("ok"); setTimeout(() => { btn.textContent = o; btn.classList.remove("ok"); }, 1600); };
  const fallback = () => { const a = document.createElement("textarea"); a.value = t; a.style.position = "fixed"; a.style.opacity = "0"; document.body.appendChild(a); a.select();
    try { document.execCommand("copy"); done(); } catch (e) { prompt("Скопіюйте:", t); } a.remove(); };
  if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(t).then(done, fallback); else fallback();
}

/* ---------- підказка до діаграм ---------- */
const tip = document.createElement("div"); tip.className = "tip"; tip.hidden = true; document.addEventListener("DOMContentLoaded", () => document.body.appendChild(tip));
function showTip(e, html) { tip.innerHTML = html; tip.hidden = false; const r = e.target.getBoundingClientRect(); tip.style.left = Math.min(window.innerWidth - 240, Math.max(8, r.left + r.width / 2 - 110)) + "px"; tip.style.top = (window.scrollY + r.top - 44) + "px"; }
function hideTip() { tip.hidden = true; }

/* ================= Вкладка ================= */
const PAGE = 50;
const YEAR = {k: "rik", label: "Рік", get: null, all: "Будь-який рік", order: "desc"};

function initTab(T) {
  T.all = []; T.view = []; T.shown = 0; T.meta = {}; T.loaded = null; T.extraOn = false;
  T.filters = (T.filters || []).slice();
  if (!T.soon) { const y = {...YEAR, get: r => { const d = T.date(r); return d ? [d.slice(0, 4)] : []; }}, ci = T.filters.findIndex(f => f.type === "chips");
    ci >= 0 ? T.filters.splice(ci + 1, 0, y) : T.filters.push(y); }
  T.st = blankState(T);
  const el = T.el = document.createElement("section");
  el.className = "panel"; el.id = "panel-" + T.key; el.setAttribute("role", "tabpanel"); el.hidden = true;
  if (T.soon) { el.innerHTML = `<div class="soon">${T.soonHtml}</div>`; return el; }
  el.innerHTML = `
  <div class="layout">
    <aside class="side" aria-label="Фільтри">
      <div class="side-h"><b>Фільтри</b><button class="lnk reset" type="button">Скинути все</button><button class="lnk close" type="button" aria-label="Закрити">✕</button></div>
      <div class="fl"></div>
      <div class="tg"></div>
    </aside>
    <div class="main">
      <div class="bar">
        <input class="q" type="search" placeholder="Пошук: усі слова мають бути; * — будь-яке закінчення (позовн* давн*)" aria-label="Пошук у розділі">
        <select class="sort" aria-label="Порядок"></select>
        <button class="btn fbtn" type="button">Фільтри</button>
      </div>
      <div class="act"><span class="count" aria-live="polite">Завантаження…</span><span class="chipsel"></span>
        <button class="lnk ovt" type="button" aria-expanded="false">Огляд у діаграмах</button></div>
      <div class="ov" hidden></div>
      <div class="list"></div>
      <button class="more btn" type="button" hidden>Показати ще</button>
    </div>
  </div>`;
  T.sorts.forEach(s => $(".sort", el).insertAdjacentHTML("beforeend", `<option value="${s.k}">${esc(s.label)}</option>`));
  if (T.sorts.length < 2) $(".sort", el).hidden = true;
  // фільтри
  for (const f of T.filters) {
    if (f.type === "chips") $(".fl", el).insertAdjacentHTML("beforeend", `<div class="f"><label>${esc(f.label)}</label><div class="chips" data-f="${f.k}"></div></div>`);
    else $(".fl", el).insertAdjacentHTML("beforeend", `<div class="f"><label for="f-${T.key}-${f.k}">${esc(f.label)}</label><select id="f-${T.key}-${f.k}" data-f="${f.k}"></select></div>`);
  }
  $(".tg", el).innerHTML = (T.toggles || []).map(t => `<button type="button" class="chip" data-t="${t.k}" aria-pressed="false">${esc(t.label)}</button>`).join("")
    + (T.extra ? `<button type="button" class="chip extra" data-x="1"></button>` : "");
  // події
  const q = $(".q", el);
  q.addEventListener("input", debounce(() => { T.st.q = q.value; T.st.id = null; apply(T); }, 220));
  $(".sort", el).addEventListener("change", e => { T.st.sort = e.target.value; apply(T); });
  $$("select[data-f]", el).forEach(s => s.addEventListener("change", () => { T.st.f[s.dataset.f] = s.value; T.st.id = null; apply(T); }));
  el.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b || !el.contains(b)) return;
    if (b.dataset.t) { T.st.t.has(b.dataset.t) ? T.st.t.delete(b.dataset.t) : T.st.t.add(b.dataset.t); T.st.id = null; apply(T); }
    else if (b.dataset.cv !== undefined) { const f = b.closest("[data-f]").dataset.f, s = new Set(T.st.f[f]); s.has(b.dataset.cv) ? s.delete(b.dataset.cv) : s.add(b.dataset.cv); T.st.f[f] = [...s]; T.st.id = null; apply(T); }
    else if (b.dataset.x) loadExtra(T, b);
    else if (b.classList.contains("reset")) { T.st = blankState(T); q.value = ""; apply(T); }
    else if (b.dataset.rm) { removeChip(T, b.dataset.rm); if (b.dataset.rm === "q") q.value = ""; apply(T); }
    else if (b.classList.contains("more")) more(T);
    else if (b.classList.contains("fbtn")) { el.classList.add("side-open"); $(".side .close", el).focus(); }
    else if (b.classList.contains("close")) el.classList.remove("side-open");
    else if (b.classList.contains("ovt")) { const ov = $(".ov", el); ov.hidden = !ov.hidden; b.setAttribute("aria-expanded", String(!ov.hidden)); LS("cl:ov", ov.hidden ? "0" : "1"); if (!ov.hidden) charts(T); }
    else if (b.dataset.cf) { T.st.f[b.dataset.cf] = b.dataset.cvv; T.st.id = null; apply(T); }
    else if (b.dataset.cite !== undefined) { const r = T.byId.get(b.dataset.cite); if (r) copyText(T.cite(r), b); }
    else if (b.dataset.perm !== undefined) copyText(recUrl(T, b.dataset.perm), b);
    else if (b.dataset.dii !== undefined && T.dii) T.dii(b, T);      // власна дія картки (Суд ЄС: оригінал)
  });
  if (LS("cl:ov") === "1") { $(".ov", el).hidden = false; $(".ovt", el).setAttribute("aria-expanded", "true"); }
  return el;
}
// порожній def — жоден чип не підсвічено й показано все; тоді й підвантажені колегії не звужують відбір
const chipDef = (T, f) => [...(f.def || []), ...((f.def || []).length && T.extraOn && T.extra.chip && f.k === T.extra.chip[0] ? [T.extra.chip[1]] : [])];
function blankState(T) {
  const f = {}; (T.filters || []).forEach(x => f[x.k] = x.type === "chips" ? chipDef(T, x) : "");
  return {q: "", f, t: new Set(), sort: (T.sorts || [{}])[0].k, id: null};
}
function removeChip(T, key) {
  if (key === "q") T.st.q = ""; else if (key === "id") T.st.id = null;
  else if (key.startsWith("t:")) T.st.t.delete(key.slice(2));
  else if (key.startsWith("f:")) { const f = T.filters.find(x => x.k === key.slice(2)); T.st.f[f.k] = f.type === "chips" ? chipDef(T, f) : ""; }
}

function prep(T, recs) {
  for (const r of recs) T.byId.set(T.id(r), r);      // спершу всі ідентифікатори: фільтри можуть посилатися на інші записи
  for (const r of recs) {
    r._f = {}; for (const f of T.filters) r._f[f.k] = (f.get(r) || []).filter(v => v !== undefined && v !== null && v !== "").map(String);
    r._t = T.text(r) || "";
    T.byId.set(T.id(r), r);
  }
}
function load(T) {
  if (T.soon) return Promise.resolve();
  if (T.loaded) return T.loaded;
  T.byId = new Map();
  T.loaded = T.load().then(({records, updated, meta}) => {
    T.meta = meta || {}; T.updated = updated || ""; T.all = records; prep(T, T.all);
    // стара адреса запису (meta.perenapravlennia джерела: {старий id: новий id | {do}}) відкриває чинний запис (раунд 3)
    const per = T.meta.perenapravlennia || {};
    if (T.st.id && per[T.st.id] && !T.byId.has(T.st.id)) { T.pereneseno = T.st.id; T.st.id = per[T.st.id].do || per[T.st.id]; }
    tabCount(T);
    if (T.extra) { const b = $("[data-x]", T.el); b.textContent = T.extra.label(T); }
    if (T.st.id && !T.byId.has(T.st.id) && T.extra) return loadExtra(T, $("[data-x]", T.el)).then(() => apply(T));
    apply(T);
  }).catch(e => { $(".count", T.el).textContent = "Не вдалося завантажити дані (" + e.message + "). Оновіть сторінку пізніше."; T.loaded = null; });
  return T.loaded;
}
function loadExtra(T, b) {
  if (T.extraOn || T.extraLoading) return T.extraLoading || Promise.resolve();
  b.textContent = T.extra.loading; b.disabled = true;
  return T.extraLoading = T.extra.load().then(recs => {
    prep(T, recs); T.all = T.all.concat(recs); T.extraOn = true;
    if (T.extra.chip && T.st.f[T.extra.chip[0]].length) T.st.f[T.extra.chip[0]] = [...new Set([...T.st.f[T.extra.chip[0]], T.extra.chip[1]])];
    b.remove(); tabCount(T); apply(T);
  }).catch(e => { b.textContent = T.extra.error || "Колегії: не вдалося завантажити"; b.disabled = false; T.extraLoading = null; });
}
function tabCount(T) {
  const n = $("#n-" + T.key);
  // countIf — що рахувати в основній кількості (українська вкладка: без процесуальних, додаткових і кадрових постанов ВП ВС)
  if (n) n.textContent = T.noun(T.countIf ? T.all.filter(T.countIf).length : T.all.length) + (T.updated ? " · оновл. " + fmt(T.updated).slice(0, 5) : "");
  if (n && T.pidkazka) n.title = T.pidkazka(T);        // Д4: дата перевірки, останні акти, відомі прогалини (раунд 3)
  if (T === CUR) head();
}

/* ---------- відбір і фасети ---------- */
function apply(T, keepScroll) {
  if (!T.all.length) return;
  const st = T.st, ps = pats(st.q), tog = (T.toggles || []).filter(t => st.t.has(t.k));
  const qok = T.all.map(r => !ps.length || ps.every(p => p.test(r._t)));
  const okF = (r, f) => { const s = st.f[f.k], v = r._f[f.k];
    if (f.type === "chips") return !s.length || v.some(x => s.includes(x)); return !s || v.includes(s); };
  const base = (r, i, skip) => st.id ? T.id(r) === st.id : qok[i] && tog.every(t => t.test(r, T)) && T.filters.every(f => f === skip || okF(r, f));
  T.view = T.all.filter((r, i) => base(r, i, null));
  const s = T.sorts.find(x => x.k === st.sort) || T.sorts[0];
  T.view.sort((a, b) => String(s.key(b) || "").localeCompare(String(s.key(a) || "")));
  // фасети: кількість за кожним значенням серед записів, що проходять усі інші умови
  for (const f of T.filters) {
    const cnt = new Map();
    T.all.forEach((r, i) => { if (base(r, i, f)) for (const v of r._f[f.k]) cnt.set(v, (cnt.get(v) || 0) + 1); });
    const allVals = new Set(); T.all.forEach(r => r._f[f.k].forEach(v => allVals.add(v)));
    let vals = [...allVals];
    const nm = v => f.name ? f.name(v, f.byName ? T.all.find(r => r._f[f.k][0] === v) : null) : v;
    const last = v => (f.last || []).includes(v) ? 1 : 0;
    if (f.order === "freq") vals.sort((a, b) => last(a) - last(b) || (cnt.get(b) || 0) - (cnt.get(a) || 0) || nm(a).localeCompare(nm(b), "uk"));
    else if (f.order === "desc") vals.sort((a, b) => b.localeCompare(a));
    else if (f.order === "key") vals.sort();
    else if (f.order === "list") { const ix = v => { const i = (f.list || []).indexOf(v); return i < 0 ? 99 : i; }; vals.sort((a, b) => ix(a) - ix(b)); }
    else vals.sort((a, b) => nm(a).localeCompare(nm(b), "uk"));
    f._names = f._names || {}; vals.forEach(v => f._names[v] = nm(v));
    if (f.type === "chips") {
      $(`.chips[data-f="${f.k}"]`, T.el).innerHTML = vals.map(v => `<button type="button" class="chip${st.f[f.k].includes(v) ? " on" : ""}" data-cv="${esc(v)}" aria-pressed="${st.f[f.k].includes(v)}">${esc(nm(v))} <span class="c">${num(cnt.get(v) || 0)}</span></button>`).join("");
    } else {
      const sel = $(`select[data-f="${f.k}"]`, T.el), cur = st.f[f.k];
      let html = `<option value="">${esc(f.all)}</option>`, og = null;
      for (const v of vals) {
        const c = cnt.get(v) || 0; if (!c && v !== cur) continue;
        const g = f.group ? f.group(v) : null;
        if (g !== og) { if (og !== null) html += "</optgroup>"; if (g) html += `<optgroup label="${esc(g)}">`; og = g; }
        html += `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(nm(v))} (${num(c)})</option>`;
      }
      if (og) html += "</optgroup>";
      sel.innerHTML = html; sel.value = cur;
      if (f.hideEmpty) sel.closest(".f").style.display = allVals.size ? "" : "none";    // даних ще немає — фільтра не показувати
      sel.closest(".f").classList.toggle("on", !!cur);
    }
  }
  $$(".tg [data-t]", T.el).forEach(b => { const on = st.t.has(b.dataset.t); b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
  // обрані фільтри
  const chips = [];
  if (st.id) chips.push(["id", "Окремий запис"]);
  if (st.q.trim()) chips.push(["q", `«${st.q.trim()}»`]);
  for (const f of T.filters) {
    if (f.type === "chips") { const d = chipDef(T, f).sort().join(), c = st.f[f.k].slice().sort().join(); if (c !== d) chips.push(["f:" + f.k, f.label + ": " + (st.f[f.k].map(v => f._names[v] || v).join(", ") || "жодного")]); }
    else if (st.f[f.k]) chips.push(["f:" + f.k, f.label + ": " + (f._names[st.f[f.k]] || st.f[f.k])]);
  }
  for (const t of tog) chips.push(["t:" + t.k, t.label]);
  $(".chipsel", T.el).innerHTML = chips.map(([k, l]) => `<button type="button" class="sel" data-rm="${esc(k)}" title="Прибрати">${esc(l)} <span aria-hidden="true">×</span></button>`).join("")
    + (chips.length > 1 ? `<button type="button" class="lnk reset">Скинути все</button>` : "");
  const nf = chips.filter(c => c[0] !== "q").length;
  $(".fbtn", T.el).textContent = nf ? `Фільтри (${nf})` : "Фільтри";
  $(".count", T.el).textContent = T.view.length === T.all.length ? `Показано всі ${T.noun(T.all.length)}` : `Знайдено ${T.noun(T.view.length)} з ${num(T.all.length)}`;
  $(".list", T.el).innerHTML = ""; T.shown = 0; more(T);
  if (!$(".ov", T.el).hidden) charts(T);
  if (T === CUR) writeHash(T);
  if (st.id) { const d = $(".list details", T.el); if (d) d.open = true; }
}
function more(T) {
  const ps = pats(T.st.q), part = T.view.slice(T.shown, T.shown + PAGE);
  $(".list", T.el).insertAdjacentHTML("beforeend", part.map(r => cardHtml(T, r, ps)).join(""));
  T.shown += part.length; $(".more", T.el).hidden = T.shown >= T.view.length;
  if (!T.view.length) $(".list", T.el).innerHTML = `<p class="empty">Нічого не знайдено. Спробуйте прибрати частину фільтрів або змінити слова пошуку.</p>`;
}
function cardHtml(T, r, ps) {
  const c = T.card(r, ps, T), id = esc(T.id(r));
  const lead = (c.lead || "").replace(/\s+/g, " ").slice(0, 400);
  return `<details><summary><span class="date">${c.date}</span><span class="title">${c.title}</span>
    <span class="meta">${c.badges}</span>${lead ? `<span class="lead">${hlp(lead, ps)}</span>` : ""}</summary>
    <div class="body"><div class="acts"><button type="button" class="lnk" data-cite="${id}">Копіювати реквізити</button><button type="button" class="lnk" data-perm="${id}">Посилання на картку</button></div>${c.body}</div></details>`;
}

/* ---------- огляд у діаграмах (одна серія — один колір; підпис значення на кінці) ---------- */
function charts(T) {
  const ov = $(".ov", T.el);
  ov.innerHTML = T.charts.map((c, i) => {
    const f = T.filters.find(x => x.k === c.filter), cnt = new Map();
    T.view.forEach(r => r._f[f.k].forEach(v => cnt.set(v, (cnt.get(v) || 0) + 1)));
    let items = [...cnt.entries()];
    if (c.type === "col") items.sort((a, b) => a[0].localeCompare(b[0]));
    else { items.sort((a, b) => b[1] - a[1]); items = items.slice(0, c.top || 8); }
    const max = Math.max(1, ...items.map(x => x[1]));
    const nm = v => (f._names && f._names[v]) || v;
    const bars = items.map(([v, n]) => {
      const lab = `${nm(v)}: ${T.noun(n)}`;
      return c.type === "col"
        ? `<button type="button" class="cb" data-cf="${f.k}" data-cvv="${esc(v)}" aria-label="${esc(lab)} — показати" data-tip="${esc(lab)}"><span class="v">${num(n)}</span><span class="m" style="height:${Math.max(2, n / max * 100)}%"></span><span class="x">${esc(v)}</span></button>`
        : `<button type="button" class="hb" data-cf="${f.k}" data-cvv="${esc(v)}" aria-label="${esc(lab)} — показати" data-tip="${esc(lab)}"><span class="x">${esc(nm(v))}</span><span class="t"><span class="m" style="width:${Math.max(1, n / max * 100)}%"></span><span class="v">${num(n)}</span></span></button>`;
    }).join("");
    return `<figure class="ch ${c.type === "bar" ? "hbar" : c.type}"><figcaption>${esc(c.label)}${T.view.length !== T.all.length ? " (у відібраному)" : ""}</figcaption><div class="plot">${bars || '<span class="note">Немає даних</span>'}</div></figure>`;
  }).join("") + `<p class="note">Натисніть на стовпчик, щоб відібрати ці записи.</p>`;
  $$("[data-tip]", ov).forEach(b => { b.addEventListener("mouseenter", e => showTip(e, esc(b.dataset.tip))); b.addEventListener("mouseleave", hideTip); b.addEventListener("focus", e => showTip(e, esc(b.dataset.tip))); b.addEventListener("blur", hideTip); });
}

/* ---------- адреса: #вкладка?q=…&фільтр=…&t=…&sort=…&id=… ---------- */
function hashOf(T) {
  const p = new URLSearchParams(), st = T.st;
  if (T.soon) return "#" + T.hash;
  if (st.id) p.set("id", st.id);
  if (st.q.trim()) p.set("q", st.q.trim());
  for (const f of T.filters) {
    if (f.type === "chips") { const d = chipDef(T, f).sort().join(), c = st.f[f.k].slice().sort().join(); if (c !== d) p.set(f.k, st.f[f.k].join(",") || "-"); }
    else if (st.f[f.k]) p.set(f.k, st.f[f.k]);
  }
  if (st.t.size) p.set("t", [...st.t].join(","));
  if (st.sort !== T.sorts[0].k) p.set("sort", st.sort);
  return "#" + T.hash + (p.toString() ? "?" + p.toString() : "");
}
function writeHash(T) {
  const h = hashOf(T);
  if (location.hash !== h) history.replaceState(null, "", location.pathname + location.search + h);
}
function readHash(T, query) {
  let p; try { p = new URLSearchParams(query || ""); } catch (e) { p = new URLSearchParams(""); }
  T.st = blankState(T);
  T.st.q = p.get("q") || ""; T.st.id = p.get("id") || null;
  for (const f of T.filters) if (p.has(f.k)) T.st.f[f.k] = f.type === "chips" ? (p.get(f.k) === "-" ? [] : p.get(f.k).split(",")) : p.get(f.k);
  if (p.get("t")) p.get("t").split(",").forEach(t => T.st.t.add(t));
  if (p.get("sort") && T.sorts.some(s => s.k === p.get("sort"))) T.st.sort = p.get("sort");
  if (T.el && !T.soon) { $(".q", T.el).value = T.st.q; $(".sort", T.el).value = T.st.sort; }
}

/* ================= Оболонка ================= */
let CUR = null;
let BYHASH = {};
const LAST = "case-law-all-in-one:vkladka";
function head() {
  const T = CUR, nx = T.freq && T.freq.next ? fmtNext(T.freq.next()) : "";
  $("#sub").textContent = T.sub;
  $("#upd").innerHTML = (T.updated ? `<b>Оновлено ${fmt(T.updated)}</b> · ` : "") + `оновлюється ${esc(T.freq.text)}` + (nx ? ` · наступне оновлення орієнтовно ${esc(nx)}` : "");
}
function show(T, query) {
  CUR = T;
  for (const x of TABS) { x.el.hidden = x !== T; const b = $("#tab-" + x.key); b.setAttribute("aria-selected", String(x === T)); b.tabIndex = x === T ? 0 : -1; }
  $("#h1").textContent = T.h1; document.title = T.label + " — Judex";
  $("#foot").innerHTML = T.foot;
  if (query !== undefined) readHash(T, query);
  head();
  LS(LAST, T.key);
  if (T.soon) return Promise.resolve();
  if (T.all.length) apply(T);
  return load(T);
}
function route() {
  const [h, q] = location.hash.slice(1).split("?");
  let k = h;
  try { k = decodeURIComponent(h); } catch (e) { k = h; }       // хибне %-кодування в адресі — не помилка сторінки (знахідка 36)
  const T = BYHASH[k] || TABS[0];
  return show(T, q || "");
}
function countView() {
  try { if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({path: location.pathname + location.hash.split("?")[0]}); } catch (e) {}
}

/* ---------- пошук у всіх розділах ---------- */
function globalSearch(q) {
  const box = $("#gres"), ps = pats(q);
  if (!ps.length) { box.hidden = true; box.innerHTML = ""; return; }
  const parts = TABS.filter(T => !T.soon).map(T => {
    if (!T.all.length) return `<span class="gi wait">${esc(T.label)}: завантаження…</span>`;
    const n = T.all.reduce((s, r) => s + (ps.every(p => p.test(r._t)) ? 1 : 0), 0);
    return `<button type="button" class="gi" data-g="${T.key}"${n ? "" : " disabled"}>${esc(T.label)}: <b>${num(n)}</b>${T.extra && !T.extraOn ? ` <span class="note">(${esc(T.extra.short || "без колегій")})</span>` : ""}</button>`;
  });
  box.innerHTML = `<span class="note">Знайдено в розділах:</span> ` + parts.join(""); box.hidden = false;
}

function start() {
  BYHASH = Object.fromEntries(TABS.map(t => [t.hash, t]));
  const nav = $("#tabs");
  nav.innerHTML = TABS.map(T => `<button class="tab" role="tab" id="tab-${T.key}" aria-controls="panel-${T.key}" data-h="${T.hash}" type="button">
    <span class="tl">${esc(T.label)}</span>${T.small ? `<small>${esc(T.small)}</small>` : ""}<span class="n" id="n-${T.key}"></span></button>`).join("");
  const wrap = $("#panels");
  TABS.forEach(T => wrap.appendChild(initTab(T)));
  nav.addEventListener("click", e => { const b = e.target.closest(".tab"); if (!b) return;
    const T = BYHASH[b.dataset.h]; if (T !== CUR) location.hash = hashOf(T); });
  nav.addEventListener("keydown", e => { if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return; const i = TABS.indexOf(CUR) + (e.key === "ArrowRight" ? 1 : -1);
    const T = TABS[(i + TABS.length) % TABS.length]; location.hash = hashOf(T); $("#tab-" + T.key).focus(); });
  let lastTab = location.hash.split("?")[0];
  window.addEventListener("hashchange", () => { const t = location.hash.split("?")[0]; route(); if (t !== lastTab) { countView(); lastTab = t; } });
  // глобальний пошук
  const g = $("#gq"), gs = debounce(() => globalSearch(g.value), 250);
  g.addEventListener("input", gs);
  $("#gres").addEventListener("click", e => { const b = e.target.closest("[data-g]"); if (!b) return; const T = TABS.find(t => t.key === b.dataset.g);
    T.st.q = g.value; location.hash = "#" + T.hash + "?q=" + encodeURIComponent(g.value.trim()); });
  // теми
  const th = $("#theme");
  th.addEventListener("change", () => { document.documentElement.dataset.theme = th.value; LS("cl:tema", th.value); });
  th.value = document.documentElement.dataset.theme;
  document.addEventListener("keydown", e => { if (e.key === "Escape") $$(".panel.side-open").forEach(p => p.classList.remove("side-open")); });
  Promise.resolve(route()).finally(() => TABS.filter(T => T !== CUR && !T.soon).reduce((p, T) => p.then(() => load(T)), Promise.resolve()).then(() => { if ($("#gq").value) globalSearch($("#gq").value); }));
}
document.addEventListener("DOMContentLoaded", start);

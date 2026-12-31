/* ================= Вкладки: джерела даних, фільтри, картки, реквізити ================= */

const DANI = "/dani/";   // дані вкладок — на цьому ж сайті (копіює щоденна автоматизація)

const getJSON = url => fetch(url, {cache: "no-cache"}).then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); });
const arr = v => Array.isArray(v) ? v : (v ? [v] : []);
const linkA = (u, t) => u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${t}</a>` : "";

/* ---------- Зарубіжна конституційна практика ---------- */
const RES_K = {"неконституційний": "bad", "незаконний (скасовано)": "bad", "частково неконституційний": "mid",
  "конституційний": "good", "неконституційний (законодавча прогалина)": "mid", "тлумачення": "oth", "інше": "oth"};
const codRub = r => [...new Set(arr(r.codices).flatMap(c => arr(c.rub).map(([k, n]) => k + " " + n)))];   // рубрики précis CODICES
const TAB_K = {
  key: "k", hash: "konstytutsiina", noun: nRish,
  label: "Зарубіжна конституційна практика",
  h1: "Рішення конституційних судів: контроль конституційності актів",
  sub: "Рішення по суті щодо конституційності законів, підзаконних актів і міжнародних договорів. Короткий зміст і переклад резолютивної частини — українською.",
  freq: {text: "щотижня, у понеділок", next: () => nextWeekly([1], 20, 0)},
  foot: `Джерела — офіційні сайти та відкриті дані конституційних судів.
    Короткий зміст і переклад підготовлено автоматизовано й не є офіційним перекладом: перед використанням звіряйте з оригіналом рішення за посиланням.`,
  async load() {
    const d = await getJSON(DANI + "k.json");
    return {records: d.rishennia || [], updated: (d.meta || {}).updated, meta: d.meta || {}};
  },
  id: r => r.id, date: r => r.date,
  text: r => [r.title_uk, r.act_uk, r.summary_uk, r.operative_uk, r.number, r.country, r.court_name, arr(r.keywords_uk).join(" ")].join(" "),
  filters: [
    {k: "sud", label: "Суд", get: r => [r.court], name: (v, r) => r ? r.country : v, all: "Усі суди", byName: true},
    {k: "kat", label: "Категорія", get: r => arr(r.kategorii), all: "Усі категорії", order: "freq"},
    {k: "pr", label: "Принцип", get: r => arr(r.pryntsypy), all: "Усі принципи", order: "freq"},
    {k: "rez", label: "Результат", get: r => [r.result], all: "Будь-який результат"},
    {k: "cod", label: "Рубрика CODICES", get: r => codRub(r), all: "Будь-яка рубрика", order: "freq", hideEmpty: true},
  ],
  toggles: [
    {k: "nove", label: "Нові за останнє оновлення", test: (r, T) => r.added_run && r.added_run === T.meta.last_run},
    {k: "ofits", label: "Лише з офіційних джерел", test: r => r.official !== false},
  ],
  sorts: [{k: "date", label: "Спершу новіші рішення", key: r => (r.date || "") + r.id}, {k: "added", label: "Спершу останні додані", key: r => addedKey(r.added, r.date) + r.id}],
  charts: [{label: "Рішення за роками", filter: "rik", type: "col"}, {label: "Найбільше рішень — суди", filter: "sud", type: "bar", top: 8}],
  card(r, ps, T) {
    return {
      date: fmt(r.date), title: hlp(r.title_uk, ps),
      badges: `<span class="b">${esc(r.country)}</span><span class="b ${RES_K[r.result] || "oth"}">${esc(r.result)}</span><span class="b g">${esc(r.number)}</span>`
        + (r.added_run && r.added_run === T.meta.last_run ? '<span class="b new">нове</span>' : "")
        + (r.official === false ? '<span class="b warn">неофіційне джерело</span>' : ""),
      lead: r.summary_uk,
      body: (r.act_uk ? `<h4>Предмет перевірки</h4><p>${hlp(r.act_uk, ps)}</p>` : "")
        + `<h4>Короткий зміст</h4><p>${hlp(r.summary_uk, ps)}</p>`
        + (r.operative_uk ? `<h4>Резолютивна частина (переклад)</h4><div class="op">${hlp(r.operative_uk, ps)}</div>` : "")
        + (arr(r.kategorii).length ? `<h4>Категорія</h4><p>${esc(r.kategorii.join(" · "))}</p>` : "")
        + (arr(r.pryntsypy).length ? `<h4>Принципи</h4><p>${esc(r.pryntsypy.join(" · "))}</p>` : "")
        + (arr(r.keywords_uk).length ? `<h4>Ключові слова</h4><p>${hlp(r.keywords_uk.join(" · "), ps)}</p>` : "")
        + `<h4>Рішення</h4><div class="docs"><div>${esc(r.court_name)}${r.kind_uk ? ", " + esc(r.kind_uk) : ""}, ${esc(r.number)}, ${fmt(r.date)}${r.published ? ` (оприлюднено ${fmt(r.published)})` : ""}</div>`
        + (r.url ? `<div>${linkA(r.url, "Сторінка рішення на сайті суду")}</div>` : "")
        + (r.doc_url && r.doc_url !== r.url ? `<div>${linkA(r.doc_url, `Текст рішення (оригінал${r.lang_name ? ", " + esc(r.lang_name) : ""})`)}</div>` : "")
        + arr(r.codices).map(c => `<div>${linkA(c.url, "Précis CODICES " + esc(c.kod))} <span class="note">(Венеційська комісія, англійською чи французькою)</span></div>`).join("")
        + (r.note ? `<div class="note">${esc(r.note)}</div>` : "") + "</div>"
        + (codRub(r).length ? `<h4>Рубрики тезауруса CODICES</h4><p>${esc(codRub(r).join(" · "))}</p>` : "")
        + (arr(r.analogichni).length ? `<h4>Аналогічні рішення щодо тієї самої норми (${r.analogichni.length})</h4><div class="docs">${r.analogichni.map(x =>
          `<div>${esc(x.number)}, ${fmt(x.date)}${x.url ? " — " + linkA(x.url, "сторінка") : ""}${x.doc_url && x.doc_url !== x.url ? ", " + linkA(x.doc_url, "текст") : ""}${x.note ? ` <span class="note">(${esc(x.note)})</span>` : ""}</div>`).join("")}</div>` : "")
    };
  },
  cite: r => `${r.court_name} (${r.country}), ${r.kind_uk ? r.kind_uk.replace(/\s*\(.*\)$/, "") + " " : ""}від ${fmt(r.date)} № ${r.number} — ${r.title_uk}.${r.url ? " " + r.url : ""}`
};

/* ---------- Висновки Венеційської комісії ---------- */
const ST_VC = s => /ще не схвалено/.test(s || "") ? "warn" : "good";
const TAB_VC = {
  key: "vc", hash: "venetsiiska", noun: nDok,
  label: "Венеційська комісія", small: "висновки, доповіді, amicus curiae",
  h1: "Висновки Венеційської комісії",
  sub: "Висновки, доповіді, amicus curiae та інші документи Європейської комісії «За демократію через право» (Венеційської комісії) з 2020 року. Короткий зміст і ключові рекомендації — українською.",
  freq: {text: "щотижня, у понеділок (нові документи з'являються переважно після пленарних сесій — у березні, червні, жовтні й грудні)", next: () => nextWeekly([1], 20, 0)},
  foot: `Джерело — документи Венеційської комісії Ради Європи (venice.coe.int, search.coe.int).
    Короткий зміст і переклад підготовлено автоматизовано й не є офіційним перекладом: перед використанням звіряйте з текстом документа за посиланням.`,
  async load() {
    const d = await getJSON(DANI + "vc.json");
    return {records: d.vysnovky || [], updated: (d.meta || {}).updated, meta: d.meta || {}};
  },
  id: r => r.id, date: r => r.date,
  text: r => [r.title_uk, r.title_en, r.summary_uk, arr(r.recommendations_uk).join(" "), r.ref, r.sprava, r.kraina, r.kind_uk, r.requested_by_uk, arr(r.keywords_uk).join(" ")].join(" "),
  filters: [
    {k: "kr", label: "Країна", get: r => [r.kraina || "Загальні документи (без країни)"], all: "Усі країни", order: "freq"},
    {k: "kat", label: "Категорія", get: r => arr(r.kategorii), all: "Усі категорії", order: "freq"},
    {k: "vyd", label: "Вид документа", get: r => [r.kind_uk], all: "Будь-який вид", order: "freq"},
    {k: "ser", label: "Серія", get: r => [r.seriia], all: "Обидві серії (CDL-AD і CDL-PI)", order: "key",
      name: v => ({"CDL-AD": "CDL-AD — ухвалені Комісією висновки й доповіді",
                   "CDL-PI": "CDL-PI — публічна інформація: невідкладні висновки до схвалення пленарною сесією, збірники тощо"})[v] || v},
  ],
  toggles: [
    {k: "nove", label: "Нові за останнє оновлення", test: (r, T) => r.added_run && r.added_run === T.meta.last_run},
    {k: "ua", label: "Лише щодо України", test: r => r.kraina_kod === "UKR"},
  ],
  sorts: [{k: "date", label: "Спершу новіші документи", key: r => (r.date || "") + r.id}, {k: "added", label: "Спершу останні додані", key: r => addedKey(r.added, r.date) + r.id}],
  charts: [{label: "Документи за роками", filter: "rik", type: "col"}, {label: "Найбільше документів — країни", filter: "kr", type: "bar", top: 8}],
  card(r, ps, T) {
    const docs = arr(r.movy).map(m => `<div>${linkA(m.pdf, "Текст документа (" + esc(m.nazva) + ")")}</div>`).join("");
    return {
      date: fmt(r.date), title: hlp(r.title_uk || r.title_en, ps),
      badges: (r.kraina ? `<span class="b">${esc(r.kraina)}</span>` : "") + `<span class="b">${esc(r.kind_uk || "")}</span>`
        + (r.status ? `<span class="b ${ST_VC(r.status)}">${esc(r.status)}</span>` : "") + `<span class="b g">${esc(r.ref)}</span>`
        + (r.sprava ? `<span class="b g">справа ${esc(r.sprava)}</span>` : "")
        + (r.added_run && r.added_run === T.meta.last_run ? '<span class="b new">нове</span>' : ""),
      lead: r.summary_uk,
      body: `<h4>Короткий зміст</h4><p>${hlp(r.summary_uk, ps)}</p>`
        + (arr(r.recommendations_uk).length ? `<h4>Ключові рекомендації</h4><ul>${r.recommendations_uk.map(x => `<li>${hlp(x, ps)}</li>`).join("")}</ul>` : "")
        + (arr(r.kategorii).length ? `<h4>Категорія</h4><p>${esc(r.kategorii.join(" · "))}</p>` : "")
        + (arr(r.keywords_uk).length ? `<h4>Ключові слова</h4><p>${hlp(r.keywords_uk.join(" · "), ps)}</p>` : "")
        + `<h4>Документ</h4><div class="docs"><div>${esc(r.ref)}${r.sprava ? ", справа № " + esc(r.sprava) : ""}${r.date ? ", " + fmt(r.date) : ""}</div>`
        + (r.plenary_uk ? `<div>${esc(r.plenary_uk)}</div>` : "") + (r.adoption_uk ? `<div class="note">${esc(r.adoption_uk)}</div>` : "")
        + (r.requested_by_uk ? `<div>Звернувся: ${esc(r.requested_by_uk)}</div>` : "")
        + (r.title_en ? `<div class="note">${hlp(r.title_en, ps)}</div>` : "")
        + (r.url_spravy ? `<div>${linkA(r.url_spravy, "Сторінка справи на сайті Венеційської комісії")}</div>` : "") + docs
        + (arr(r.pov_yazani).length ? `<div>Пов'язані документи: ${esc(r.pov_yazani.join(", "))}</div>` : "")
        + (r.note ? `<div class="note">${esc(r.note)}</div>` : "") + "</div>"
    };
  },
  cite: r => `Венеційська комісія, ${r.kind_uk || "документ"} ${r.ref}${r.sprava ? " (справа № " + r.sprava + ")" : ""}${r.date ? " від " + fmt(r.date) : ""} — ${r.title_uk || r.title_en}.${r.doc_url ? " " + r.doc_url : ""}`
};

/* ---------- Зарубіжна дисциплінарна практика щодо суддів ---------- */
const SAN_D = {
  "звільнення з посади": "bad", "пропозиція звільнити": "bad", "примусова відставка": "bad",
  "відставка або угода не обіймати посаду": "bad", "кримінальне покарання": "bad",
  "зупинення повноважень": "mid", "тимчасове відсторонення": "mid", "пониження / обмеження": "mid",
  "штраф / зменшення винагороди": "mid", "осуд (censure)": "oth", "догана": "oth",
  "попередження / зауваження": "oth", "інше стягнення": "oth", "порушення встановлено, стягнення не визначено": "g",
  "стягнення не визначено": "g", "без стягнення": "good", "закриття справи": "good"};
const TAB_D = {
  key: "d", hash: "dystsyplinarna", noun: nRish,
  label: "Зарубіжна дисциплінарна практика щодо суддів",
  h1: "Дисциплінарна практика щодо суддів: зарубіжні органи і суди",
  sub: "Рішення дисциплінарних органів і судів щодо суддів — США (штати й федеральні суди), Литва, Чехія, Словаччина, Латвія, Фінляндія, Онтаріо — з 2024 року. Короткий зміст — українською.",
  freq: {text: "щомісяця, у понеділок після 6-го числа", next: () => nextMondayAfter(6, 20, 0)},
  foot: `Джерела — офіційні сайти дисциплінарних органів і судів, Judicial Conduct Reporter.
    Рішення латвійських органів подано без імен суддів. Короткий зміст підготовлено автоматизовано й не є офіційним перекладом: перед використанням звіряйте з оригіналом за посиланням.`,
  async load() {
    const d = await getJSON(DANI + "d.json");
    return {records: d.rishennia || [], updated: (d.meta || {}).updated, meta: d.meta || {}};
  },
  id: r => r.id, date: r => r.date,
  text: r => [r.title_uk, r.misconduct_uk, arr(r.kategorii).join(" "), r.summary_uk, r.sanction_uk, r.number, r.judge, r.judge_position_uk,
    r.jurisdiction, r.body, arr(r.keywords_uk).join(" ")].join(" "),
  filters: [
    {k: "yur", label: "Юрисдикція", get: r => [r.jurisdiction || r.country], all: "Усі юрисдикції"},
    {k: "por", label: "Вид порушення", get: r => arr(r.kategorii), all: "Будь-яке порушення", order: "freq", last: ["обставини не розкрито"]},
    {k: "st", label: "Стягнення", get: r => [r.sanction], all: "Будь-яке стягнення", order: "freq"},
  ],
  toggles: [
    {k: "nove", label: "Нові за останнє оновлення", test: (r, T) => r.added_run && r.added_run === T.meta.last_run},
    {k: "ssha", label: "Лише США", test: r => r.country === "США"},
    {k: "ievr", label: "Лише Європа і Канада", test: r => r.country !== "США"},
  ],
  sorts: [{k: "date", label: "Спершу новіші рішення", key: r => (r.date || "") + r.id}, {k: "added", label: "Спершу останні додані", key: r => addedKey(r.added, r.date) + r.id}],
  charts: [{label: "Рішення за роками", filter: "rik", type: "col"}, {label: "Стягнення", filter: "st", type: "bar", top: 8}],
  card(r, ps, T) {
    return {
      date: fmt(r.date) + (r.date_approx ? "*" : ""), title: hlp(r.title_uk, ps),
      badges: `<span class="b">${esc(r.jurisdiction || r.country)}</span><span class="b ${SAN_D[r.sanction] || "oth"}">${esc(r.sanction)}</span><span class="b g">${esc(r.number)}</span>`
        + (r.added_run && r.added_run === T.meta.last_run ? '<span class="b new">нове</span>' : ""),
      lead: r.summary_uk,
      body: (r.judge || r.judge_position_uk ? `<h4>Суддя</h4><p>${r.judge ? hlp(r.judge, ps) + (r.judge_position_uk ? ", " : "") : ""}${hlp(r.judge_position_uk || "", ps)}</p>` : "")
        + (arr(r.kategorii).length ? `<h4>Вид порушення</h4><p>${r.kategorii.map((k, i) => i ? esc(k) : `<b>${esc(k)}</b>`).join(" · ")}</p>` : "")
        + (r.misconduct_uk ? `<h4>Порушення</h4><p>${hlp(r.misconduct_uk, ps)}</p>` : "")
        + `<h4>Стягнення</h4><div class="op">${hlp(r.sanction_uk || r.sanction, ps)}</div>`
        + `<h4>Короткий зміст</h4><p>${hlp(r.summary_uk, ps)}</p>`
        + (arr(r.keywords_uk).length ? `<h4>Ключові слова</h4><p>${hlp(r.keywords_uk.join(" · "), ps)}</p>` : "")
        + `<h4>Рішення</h4><div class="docs"><div>${esc(r.body)}${r.kind_uk ? ` — ${esc(r.kind_uk)}` : ""}, ${esc(r.number)}, ${fmt(r.date)}${r.date_approx ? " (дата приблизна)" : ""}</div>`
        + (r.doc_url ? `<div>${linkA(r.doc_url, `Текст рішення (оригінал${r.lang_name ? ", " + esc(r.lang_name) : ""})`)}</div>` : "")
        + (r.url && r.url !== r.doc_url ? `<div>${linkA(r.url, "Сторінка джерела")}</div>` : "")
        + (r.note ? `<div class="note">${esc(r.note)}</div>` : "") + "</div>"
    };
  },
  cite: r => `${(r.body || "").split(" — ").pop()}${r.jurisdiction ? " (" + r.jurisdiction + ")" : ""}, ${r.number}, ${fmt(r.date)}${r.judge ? ", суддя " + r.judge : ""} — ${r.title_uk}.${r.doc_url || r.url ? " " + (r.doc_url || r.url) : ""}`
};

/* ---------- Практика Суду ЄС (лише відкриті дані CELLAR / EUR-Lex) ---------- */
const MIS_R = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"];
const dataSlovamy = d => d && d.length >= 10 ? `${+d.slice(8, 10)} ${MIS_R[+d.slice(5, 7) - 1]} ${d.slice(0, 4)} року` : fmt(d);
const SUD_CJ = {C: "Суд справедливості", T: "Загальний суд"}, SUD_CJ_R = {C: "Суду справедливості ЄС", T: "Загального суду ЄС"};
// резолютивна частина: кожен пункт «1. … 2. …» (французькою — «1) …») — з нового рядка; лише послідовні номери
const punktyCJ = s => { let out = "", i = 0; for (let k = 1; ; k++) { const m = new RegExp("(^|[.;:,’»)] )" + k + "[.)] ?(?=\\S)").exec(s.slice(i)); if (!m) break;
  const p = i + m.index + m[1].length; out += s.slice(i, p).trimEnd() + (p ? "\n" : ""); out += s.slice(p, i + m.index + m[0].length); i += m.index + m[0].length; } return out + s.slice(i); };
const ZN_CJ_K = {"1": "v2", "2": "g", "3": "good", "4": "oth"};
const spravyCJ = r => r.ss || [r.s];
const TAB_CJ = {
  key: "cj", hash: "sud-ies", noun: nRish,
  label: "Практика Суду ЄС", small: "Суд справедливості і Загальний суд",
  h1: "Практика Суду Європейського Союзу і Загального суду ЄС",
  sub: "Рішення Суду справедливості і Загального суду ЄС за весь час: реквізити, склад суду, вид провадження, держава, галузі права, значення для України, резолютивна частина (для рішень з 2020 року). Переклад українською — неофіційний і поповнюється поступово; де його ще немає, показано текст мовою оригіналу (англійською, де її немає — французькою). Рішення з 2020 року показано одразу, попередніх років — за кнопкою «+ Архів». Держава: у преюдиційних справах — держава суду, що звернувся; у позовах про невиконання зобов'язань — держава-відповідач.",
  freq: {text: "щотижня, у понеділок", next: () => nextWeekly([1], 20, 0)},
  foot: `Джерело: Бюро публікацій Європейського Союзу (CELLAR, EUR-Lex), © Європейський Союз; тексти рішень — Суд Європейського Союзу.
    Неофіційна копія метаданих і резолютивних частин та їх неофіційний переклад українською, підготовлений автоматизовано; оригінал — за кнопкою в картці, автентичні тексти — на EUR-Lex і CURIA за посиланнями в картці. Галузі права й значення для України визначено автоматично за кодами довідника практики EUR-Lex і змістом рішень.`,
  async load() {
    const j = await getJSON(DANI + "cj.json");
    this.M = j.meta || {}; this.DZ = j.derzhavy || {}; this.HN = {}; this.HZ = {};
    for (const [k, n, z] of j.haluzi || []) { this.HN[k] = n; this.HZ[k] = String(z); }
    this.HL = (j.haluzi || []).map(h => h[0]);
    return {records: j.rishennia || [], updated: this.M.onovleno, meta: this.M};
  },
  extra: {label: T => `+ Архів ${T.meta.arkhiv_vid || ""}–${T.meta.arkhiv_do || ""} (${num(T.meta.arkhiv || 0)})`, short: "без архіву до 2020 року",
    loading: "Архів: завантаження…", error: "Архів: не вдалося завантажити",
    load: () => getJSON(DANI + "cj/index.json").then(ix => Promise.all(ix.roky.map(y => getJSON(DANI + "cj/" + y + ".json")))).then(parts => parts.flatMap(j => j.p))},
  perm: id => location.origin + "/#sud-ies?id=" + encodeURIComponent(id),
  id: r => r.id, date: r => r.d,
  text: r => [spravyCJ(r).join(" "), r.nu, r.n, r.wu, r.w, r.ru, r.zs, r.k, (r.p || []).join(" "), (r.h || []).map(h => TAB_CJ.HN[h] || "").join(" "),
    (r.g || []).map(g => TAB_CJ.DZ[g] || g).join(" "), r.dp, r.ga, r.e, r.id, r.r].join(" "),
  filters: [
    {k: "sud", label: "Суд", type: "chips", get: r => [r.u], name: v => SUD_CJ[v] || v, def: [], order: "key"},
    {k: "zn", label: "Значення для України", type: "chips", get: r => r.z || [], name: v => `${v} — ${(TAB_CJ.M.znachennia || {})[v] || ""}`, def: [], order: "key"},
    {k: "hal", label: "Галузь права", get: r => r.h || [], name: v => TAB_CJ.HN[v] || v, all: "Усі галузі", order: "list",
      get list() { return TAB_CJ.HL || []; }, group: v => { const z = TAB_CJ.HZ[v]; return z ? `${z} — ${(TAB_CJ.M.znachennia || {})[z] || ""}` : null; }},
    {k: "skl", label: "Склад суду", get: r => r.k ? [r.k] : [], all: "Будь-який склад", order: "freq"},
    {k: "pr", label: "Вид провадження", get: r => r.p || [], all: "Будь-який вид провадження", order: "freq"},
    {k: "dz", label: "Держава", get: r => r.g || [], name: v => TAB_CJ.DZ[v] || v, all: "Усі держави"},
  ],
  toggles: [{k: "nove", label: "Нові за останнє оновлення", test: (r, T) => !!r.a && r.a === T.meta.onovleno},
    {k: "ua", label: "Лише повністю українською", test: r => !!(r.ru || r.wu) && (!r.w || !!r.wu) && !r.r}],
  sorts: [{k: "date", label: "Спершу новіші рішення", key: r => (r.d || "0000") + r.id},
    {k: "added", label: "Спершу останні додані", key: r => addedKey(r.a, r.d || "0000") + r.id},
    {k: "tsyt", label: "Спершу найбільше цитовані", key: r => String(r.i || 0).padStart(6, "0") + (r.d || "0000") + r.id}],
  charts: [{label: "Рішення за роками", filter: "rik", type: "col"}, {label: "Найбільше рішень — галузі права", filter: "hal", type: "bar", top: 8}],
  card(r, ps, T) {
    const HN = this.HN, ZN = this.M.znachennia || {}, ss = spravyCJ(r);
    const tekst = r.t === "reziume" ? "англійською і французькою опубліковано лише резюме" : r.t === "nema" ? "тексту англійською чи французькою немає — лише мовою провадження" : "";
    return {
      date: fmt(r.d), title: hlp(ss.join(", ") + (r.n ? " — " + (r.nu || r.n) : ""), ps),
      badges: `<span class="b">${esc(SUD_CJ[r.u])}</span>` + (r.k ? `<span class="b g">${esc(r.k)}</span>` : "")
        + (r.p || []).map(p => `<span class="b g">${esc(p)}</span>`).join("")
        + (r.g || []).map(g => `<span class="b g">${esc(this.DZ[g] || g)}</span>`).join("")
        + (r.z || []).map(z => `<span class="b ${ZN_CJ_K[z] || "g"}" title="${esc(ZN[z] || "")}">${esc(z)} · ${esc((ZN[z] || "").split(" ").slice(0, 3).join(" "))}</span>`).join("")
        + (r.a && r.a === T.meta.onovleno ? '<span class="b new">нове</span>' : "")
        + (r.v ? '<span class="b warn">витяг</span>' : "") + (r.t ? `<span class="b warn">${r.t === "reziume" ? "лише резюме" : "текст лише мовою провадження"}</span>` : ""),
      lead: r.wu || r.w,
      body: (r.w ? `<h4>Ключові слова${r.wu ? "" : " (мовою оригіналу)"}</h4><p>${hlp(r.wu || r.w, ps)}</p>` : "")
        + (r.zs ? `<h4>Суд, що звернувся</h4><p>${hlp(r.zs, ps)}</p>` : "")
        + ((r.h || []).length ? `<h4>Галузі права</h4><p>${esc(r.h.map(h => HN[h] || h).join(" · "))}</p>` : "")
        + ((r.z || []).length ? `<h4>Значення для України</h4><p>${esc(r.z.map(z => z + " — " + (ZN[z] || "")).join("; "))}</p>` : "")
        + (r.ru ? `<h4>Резолютивна частина</h4><div class="op">${hlp(punktyCJ(r.ru), ps)}</div>` : r.r ? `<h4>Резолютивна частина (мовою оригіналу)</h4><div class="op">${hlp(punktyCJ(r.r), ps)}</div>` : "")
        + (r.nu || r.wu || r.ru ? `<p><button type="button" class="lnk" data-dii="${esc(r.id)}" aria-expanded="false">Показати оригінал</button> <span class="note">переклад неофіційний</span></p><div class="orh" lang="${r.m === "fra" ? "fr" : "en"}" hidden></div>` : "")
        + `<h4>Рішення</h4><div class="docs"><div class="main">${esc(SUD_CJ[r.u])}${r.k ? ", " + esc(r.k) : ""}, рішення від ${esc(fmt(r.d))} ${ss.length > 1 ? "у справах" : "у справі"} ${esc(ss.join(", "))}${r.e ? " · " + esc(r.e) : ""} · CELEX ${esc(r.id)}</div>`
        + (r.dp || r.ga ? `<div>${r.dp ? "Суддя-доповідач: " + esc(r.dp) : ""}${r.dp && r.ga ? " · " : ""}${r.ga ? "генеральний адвокат: " + esc(r.ga) : ""}</div>` : "")
        + (r.i ? `<div>Рішень Суду ЄС, що посилаються на це рішення: ${num(r.i)}</div>` : "")
        + `<div>${linkA("https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:" + r.id, "Текст на EUR-Lex")} · ${linkA("https://curia.europa.eu/juris/liste.jsf?num=" + encodeURIComponent(r.s), "Справа на CURIA")}</div>`
        + (tekst || r.v || r.m === "fra" ? `<div class="note">${[tekst, r.v ? "опубліковано витяг (не всі пункти)" : "", r.m === "fra" ? "текст лише французькою" : ""].filter(Boolean).join("; ")}.</div>` : "") + "</div>"
    };
  },
  // оригінал: назва й ключові слова — з картки, резолютивна частина перекладених рішень — окремим файлом за рік
  async dii(b, T) {
    const r = T.byId.get(b.dataset.dii), o = b.closest(".body").querySelector(".orh"), y = (r.d || "").slice(0, 4);
    if (!o.hidden) { o.hidden = true; b.textContent = "Показати оригінал"; b.setAttribute("aria-expanded", "false"); return; }
    let rez = r.r || "";
    if (r.ru) {
      b.textContent = "Завантаження…";
      try { this.ORH = this.ORH || {}; rez = (await (this.ORH[y] = this.ORH[y] || getJSON(DANI + "cj/oryhinal/" + y + ".json")))[r.id] || ""; }
      catch (e) { delete this.ORH[y]; b.textContent = "Не вдалося завантажити — спробувати ще раз"; return; }
    }
    o.innerHTML = (r.n ? `<h4>Оригінал</h4><p>${esc(r.n)}</p>` : "") + (r.w ? `<p>${esc(r.w)}</p>` : "") + (rez ? `<div class="op">${esc(punktyCJ(rez))}</div>` : "");
    o.hidden = false; b.textContent = "Сховати оригінал"; b.setAttribute("aria-expanded", "true");
  },
  cite(r) {
    const ss = spravyCJ(r), sp = ss.length > 1 ? `у справах ${ss.slice(0, -1).join(", ")} і ${ss[ss.length - 1]}` : `у справі ${ss[0]}`;
    return `рішення ${SUD_CJ_R[r.u]}${r.k ? " (" + r.k + ")" : ""} від ${dataSlovamy(r.d)} ${sp}${r.n ? " «" + (r.nu || r.n).replace(/«([^»]*)»/g, "“$1”") + "»" : ""}${r.e ? ", " + r.e : ""}. https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:${r.id}`;
  }
};

/* ---------- Практика Верховного Суду ---------- */
const R_VS = {1: "Зразкова справа", 2: "Велика Палата", 3: "Об'єднана палата", 4: "Палата", 5: "Колегія суддів", 6: "Нові постанови ВП ВС"};
const fdv = d => d ? d.slice(8, 10) + "." + d.slice(5, 7) + "." + d.slice(0, 4) : "";
// восьмий елемент vu / vv — ідентифікація акта в базі lpd (з 20.12.2026; порожній — дані до цієї дати, без примітки)
const AKT_VS = {"ймовірно": "акт — ймовірно, звірити в ЄДРСР", "не знайдено в базі": "постанову в базі не знайдено"};
const edr = id => id ? ` · ${linkA("https://reyestr.court.gov.ua/Review/" + id, "ЄДРСР")}` : "";
const lpdA = id => id ? ` · ${linkA("https://lpd.court.gov.ua/legal-position/" + id, "позиція #" + esc(id))}` : "";
const TAB_VS = {
  key: "vs", hash: "vs", noun: nPoz,
  label: "Практика Верховного Суду", small: "зразкові справи, палати, об'єднані палати, ВП ВС",
  h1: "Практика Верховного Суду: зразкові справи, Велика Палата, об'єднані палати, палати",
  sub: "Правові позиції Верховного Суду з Бази правових позицій (lpd.court.gov.ua) і нові постанови Великої Палати з коротким змістом (розділ «Нові постанови ВП ВС» — ще до появи позицій у Базі). Позиції колегій суддів — за кнопкою «+ Колегії суддів».",
  freq: {text: "позиції lpd — щотижня, у понеділок; нові постанови ВП ВС — після перевірки, зазвичай за кілька днів", next: () => nextWeekly([1], 20, 0)},
  foot: `Джерела: правові позиції — База правових позицій Верховного Суду (lpd.court.gov.ua); розділ «Нові постанови ВП ВС» — постанови Великої Палати в Єдиному державному реєстрі судових рішень (reyestr.court.gov.ua), короткий зміст підготовлено автоматизовано.
    Класифікацію зразкових справ, ВП, ОП і палат перевірено вручну (позначка «перевірено»). Позиції колегій суддів розмічено автоматично («авто · висока / середня / низька» — надійність розмітки), резюме для них немає.
    Резюме — для позицій понад 200 слів; для коротших показано текст позиції. Неофіційна копія; чинний текст — на lpd.court.gov.ua і в ЄДРСР.`,
  async load() {
    const j = await getJSON(DANI + "vs.json");
    this.M = j.meta; this.HN = {};
    for (const [g, l] of Object.entries(j.meta.taksonomiia)) for (const [c, n] of l) this.HN[c] = n;
    this.HG = {}; for (const [g, l] of Object.entries(j.meta.taksonomiia)) for (const [c] of l) this.HG[c] = g;
    const o = (j.meta.onovleno || "").split(".");
    let dg = [];
    try { dg = ((await getJSON("/vpvs/dajdzhest.json")).p) || []; } catch (e) { dg = []; }
    return {records: j.p.concat(dg), updated: o.length === 3 ? `${o[2]}-${o[1]}-${o[0]}` : "", meta: j.meta};
  },
  extra: {label: T => `+ Колегії суддів (${num(T.meta.kolehii || 0)}, авто)`, loading: "Колегії: завантаження…", chip: ["riv", "5"], load: () => getJSON(DANI + "vk/index.json").then(ix => Promise.all(ix.roky.map(y => getJSON(DANI + "vk/" + y + ".json")))).then(parts => parts.flatMap(j => j.p))},
  id: r => String(r.i), date: r => r.d,
  text: r => [r.n, r.x, r.z, r.ms, ...arr(r.ds).flatMap(q => [q[0], q[2]])].join(" "),     // з 26.12.2026 — і номери справ та проваджень
  filters: [
    {k: "riv", label: "Рівень", type: "chips", get: r => [String(r.r)], name: v => R_VS[v], def: [], order: "key"},
    {k: "sud", label: "Суд", get: r => [r.s], all: "Усі суди"},
    {k: "yur", label: "Юрисдикція", get: r => [r.y], all: "Усі юрисдикції"},
    {k: "typ", label: "Тип питання", get: r => r.t ? [r.t] : [], name: v => (TAB_VS.M.typy || {})[v] || v, all: "Усі типи питань", order: "freq"},
    {k: "hal", label: "Галузь", get: r => r.h, name: v => (TAB_VS.HN[v] || v), group: v => TAB_VS.HG[v], all: "Усі галузі", order: "freq"},
    {k: "ch", label: "Чинність", get: r => [r.c], all: "Будь-яка чинність"},
  ],
  toggles: [{k: "perev", label: "Лише перевірені вручну", test: r => !!r.v}],
  sorts: [{k: "date", label: "Спершу новіші рішення", key: r => (r.d || "0000") + String(r.i).padStart(12, "0")},
    {k: "added", label: "Спершу останні додані", key: r => addedKey(r.a || r.op, r.d || "0000") + String(r.i).padStart(12, "0")}],
  charts: [{label: "Позиції за роками рішень", filter: "rik", type: "col"}, {label: "Найбільше позицій — галузі", filter: "hal", type: "bar", top: 8}],
  card(x, ps) {
    const HN = this.HN, M = this.M;
    if (x.dg) {
      const q = (x.ds || [])[0] || [];
      return {
        date: fdv(x.d) || "—", title: hlp(x.n, ps),
        badges: `<span class="b v2">Нова постанова ВП ВС</span><span class="b">${esc(x.y)}</span>`
          + (x.c === "містить відступ" ? '<span class="b warn">відступ від висновку</span>' : "")
          + (x.vr && x.vr !== "повна постанова" ? `<span class="b g">${esc(x.vr)}</span>` : "") + `<span class="b g">№ ${esc(x.ms)}</span>`,
        lead: x.x,
        body: (x.rz ? `<h4>Результат</h4><p>${esc(x.rz)}</p>` : "") + `<h4>Короткий зміст</h4><p>${hlp(x.x, ps).replace(/\n/g, "</p><p>")}</p>`
          + `<h4>Рішення</h4><div class="docs"><div class="main">Велика Палата ВС, постанова від ${esc(fdv(q[1]))} · справа № ${esc(q[0] || "")}${q[2] ? " · провадження № " + esc(q[2]) : ""}${edr(q[4])}</div>`
          + (x.od || []).map((id, i) => `<div>Окрема думка${x.od.length > 1 ? " " + (i + 1) : ""}${edr(id)}</div>`).join("")
          + (x.op ? `<div class="note">Оприлюднено в ЄДРСР ${esc(fdv(x.op))}${x.vrr ? ` (вступна та резолютивна частини — ${esc(fdv(x.vrr))})` : ""}. Короткий зміст підготовлено автоматизовано; правову позицію в Базі lpd Верховний Суд оприлюднює пізніше.</div>` : "") + "</div>"
      };
    }
    const hs = x.h.map(h => `<span class="b g" title="${esc(HN[h] || h)}">${esc((HN[h] || h).replace(/ \(.*\)$/, ""))}</span>`).join("");
    const vline = (v, tail) => `<div>${v[2] ? esc(v[2] === "палата" ? "палата" : v[2]) + (v[3] && v[3] !== "Велика Палата" && v[2] !== "ВП" ? " " + esc(v[3]) : "") + " · " : ""}${esc(fdv(v[1])) || "дата не встановлена"} · справа № ${esc(v[0])}${edr(v[4])}${lpdA(v[6])}${v[5] === "ймовірно" ? ` <span class="note">(${tail})</span>` : ""}${AKT_VS[v[7]] ? ` <span class="note">(${AKT_VS[v[7]]})</span>` : ""}</div>`;
    const vu = (x.vu || []).map(v => vline(v, "ймовірно: справу згадано в постанові з відступом")).join("");
    const vv = (x.vv || []).map(v => vline(v, "ймовірно: за повним текстом постанови")).join("");
    const main = d => d[0] === x.ms && d[1] === x.d;
    const docs = [...x.ds].sort((a, b) => main(b) - main(a)).map(d => `<div${main(d) ? ' class="main"' : ""}>${esc(fdv(d[1]))} · справа № ${esc(d[0])}${d[2] ? " · провадження № " + esc(d[2]) : ""}${d[3] ? " · " + esc(d[3]) : ""}${edr(d[4])}${d[5] === 1 ? ' <span class="note">— постанова, якою відступлено від позиції</span>' : d[5] === 2 ? ' <span class="note">— постанова, від висновку якої відступлено</span>' : ""}</div>`).join("");
    const dr = x.dr && x.dr.length ? `<div class="note">${x.dr[0] === "ймовірно" ? "Ймовірно: " : ""}рішення в Базі lpd не зазначено; встановлено за оглядом ВС і звірено з ЄДРСР. ${esc(x.dr[1])}</div>` : "";
    return {
      date: fdv(x.d) || "—", title: hlp(x.n, ps),
      badges: `<span class="b v${x.r}">${R_VS[x.r]}</span><span class="b">${esc(x.s !== R_VS[x.r] ? x.s : x.y)}</span><span class="b">${esc((M.typy || {})[x.t] || x.t)}${x.pt ? ": " + esc(x.pt) : ""}</span>${hs}`
        + (x.c === "від неї відступлено" ? `<span class="b bad">від неї відступлено${x.vu && x.vu[0] ? " · " + esc(fdv(x.vu[0][1])) + " № " + esc(x.vu[0][0]) : ""}</span>` : x.c === "містить відступ" ? '<span class="b warn">містить відступ</span>' : "")
        + (x.v ? '<span class="b g">перевірено</span>' : "") + (x.r === 5 && !x.v ? `<span class="b g" title="Автоматична розмітка: надійність ${esc(x.nd)}">авто · ${esc(x.nd)}</span>` : ""),
      lead: x.z || x.x,
      body: (x.z ? `<h4>Резюме</h4><p>${hlp(x.z, ps)}</p><h4>Повний текст позиції</h4><p>${hlp(x.x, ps)}</p>` : `<h4>Позиція</h4><p>${hlp(x.x, ps)}</p>`)
        + (x.c === "від неї відступлено" ? `<h4>Відступлено в постанові</h4><div class="docs">${vu || '<div class="note">Постанову не встановлено — див. lpd.court.gov.ua</div>'}</div>` : "")
        + (x.c === "містить відступ" ? `<h4>Відступлено від висновків у постановах</h4><div class="docs">${vv || '<div class="note">Не встановлено — див. текст позиції і постанову в ЄДРСР</div>'}</div>` : "")
        + `<h4>Рішення</h4><div class="docs">${docs || '<div class="note">Реквізити рішення в Базі правових позицій не зазначено — див. позицію на lpd.court.gov.ua</div>'}${dr}</div>`
        + `<h4>Юрисдикція · рубрики lpd</h4><p class="note">${esc(x.y)} · ${esc((x.rb || []).join("; "))}</p>`
        + `<div class="docs">${linkA("https://lpd.court.gov.ua/legal-position/" + x.i, `Позиція на lpd.court.gov.ua (#${esc(x.i)})`)}</div>`
    };
  },
  cite(x) {
    if (x.dg) { const q = (x.ds || [])[0] || []; return `Велика Палата Верховного Суду, постанова від ${fdv(q[1])} у справі № ${q[0]}${q[2] ? " (провадження № " + q[2] + ")" : ""} — ${x.n}. https://reyestr.court.gov.ua/Review/${q[4]}`; }
    const d = (x.ds || []).find(d => d[0] === x.ms && d[1] === x.d) || (x.ds || [])[0];
    const kind = x.r === 1 ? "рішення" : "постанова";
    const who = x.r === 2 ? "Велика Палата Верховного Суду" : `Верховний Суд у складі ${x.r === 3 ? "об'єднаної палати" : x.r === 4 ? "палати" : "колегії суддів"} ${x.s}`;
    return `Правова позиція: «${x.n}». ${d ? `${who}, ${kind} від ${fdv(d[1])} у справі № ${d[0]}${d[2] ? " (провадження № " + d[2] + ")" : ""}.` : "Реквізити рішення в Базі не зазначено."} https://lpd.court.gov.ua/legal-position/${x.i}`;
  }
};

/* Порядок «Спершу останні додані»: спершу записи з датою додавання (за нею), потім без неї (за датою рішення).
   До 20.12.2026 ключ «дата додавання + дата рішення» без позначки ставив давні записи без дати додавання
   вище за щойно додані, якщо дата рішення була пізнішою (аудит Judex, другий раунд, знахідка 27). */
const addedKey = (a, d) => (a ? "1" + a : "0") + (d || "");

/* ---------- Українська дисциплінарна практика щодо суддів ---------- */
const ORG_UA = {"1дп": "Перша Дисциплінарна палата", "2дп": "Друга Дисциплінарна палата", "3дп": "Третя Дисциплінарна палата", "ВРП": "Вища рада правосуддя", "ВП ВС": "Велика Палата ВС"};
const ORG_SH = {"1дп": "1ДП", "2дп": "2ДП", "3дп": "3ДП", "ВРП": "ВРП", "ВП ВС": "ВП ВС"};
const RZ_UA = v => /притягнуто/.test(v) ? "bad" : /скасовано/.test(v) ? "mid" : /відмовлено|закрито/.test(v) ? "good" : /без змін/.test(v) ? "oth" : "g";
const PT_UA = {"по суті": "рішення по суті", "процесуальна": "процесуальні постанови ВП ВС (повернення, відмова у відкритті, ухвали)",
  "додаткова": "додаткові постанови ВП ВС", "кадрова": "кадрові спори у ВП ВС (звільнення, призначення)"};
const STJD_UA = {"реєстр": "за реєстром стягнень ВРП (data.gov.ua); у тексті рішення не знайдено", "успадковано": "з рішення палати, залишеного без змін (за назвою; не звірено за особами)",
  "текст рішення ДП": "вид — з тексту рішення палати щодо суддів, рішення щодо яких залишено без змін", "текст рішення ВРП": "вид — з тексту рішення ВРП, яким змінено стягнення",
  "тексти рішень ДП і ВРП": "вид — з текстів рішень палати й ВРП за результатами перегляду щодо кожного судді"};
const PTD_UA = {"текст": "за текстом постанови", "реєстр": "за реєстром постанов — не звірено з текстом", "попередній файл": "за попередньою перевіркою тексту"};
// кваліфікація за стадіями (раунд 3 аудиту): лише kv — підтверджена підстава відкриття; інші групи — окремо
const KV_GR = [["kv", "Підстава відкриття справи", ""], ["kvz", "Згадано в мотивуванні", "не означає «встановлено»; потребує звірки"],
  ["kvnv", "У відкритті справи відмовлено", ""], ["kvnr", "Після розгляду ознак не встановлено", ""],
  ["kvnn", "Ознак не встановлено (стадію не визначено)", "з тексту не видно, чи це відмова відкрити справу, чи висновок після розгляду"],
  ["kvn", "Ознак не встановлено або справу не відкривали", ""],     // старі дані до раунду 5
  ["kvr", "За реєстром (стадію не встановлено)", "текст рішення не опрацьовано"]];
const uaLink = (T, id, label) => id ? `<a href="#ua?id=${encodeURIComponent(id)}">${esc(label || id.split(":").slice(1).join(" "))}</a>` : "";
function uaPereh(r, by) {           // результат перегляду рішення вищою інстанцією
  if (r.o === "ВРП") { const v = [].concat(r.vp || []).map(id => by.get(id)).filter(Boolean).sort((a, b) => (b.d || "").localeCompare(a.d || ""))[0];   /* остання постанова */ return v ? "ВП ВС: " + (v.dv || "переглянуто") : "не оскаржувалось до ВП ВС або не встановлено"; }
  if (r.o === "ВП ВС") return "";
  const v = (r.vrp || []).map(id => by.get(id)).filter(Boolean);
  if (!v.length) {                 // рішення ДП, переглянуте ВП ВС напряму (vpx; з 20.12.2026 враховано у фільтрі, знахідка 10)
    const p = (r.vpx || []).map(id => by.get(id)).filter(x => x && (!x.pt || x.pt === "по суті"));
    return p.length ? "ВП ВС: " + (p[0].dv || "переглянуто") : "не оскаржувалось до ВРП або не встановлено";
  }
  return "ВРП: " + v.map(x => x.v).join("; ");
}
const TAB_UA = {
  key: "ua", hash: "ua", noun: nRish,
  label: "Українська дисциплінарна практика щодо суддів", small: "ДП, ВРП, ВП ВС",
  h1: "Українська дисциплінарна практика щодо суддів: Дисциплінарні палати, ВРП, Велика Палата ВС",
  sub: "Рішення Дисциплінарних палат по суті, рішення Вищої ради правосуддя за скаргами на них і постанови Великої Палати Верховного Суду — з ланцюжками «Дисциплінарна палата → ВРП → ВП ВС». Суддів названо першою літерою прізвища.",
  freq: {text: "щотижня, у понеділок, а нові постанови ВП ВС — після перевірки, зазвичай за кілька днів; рішення ДП і ВРП — з відкритих даних ВРП (надходять туди із затримкою 1–2 місяці)", next: () => nextWeekly([1], 20, 0)},
  foot: `Джерела — лише загальнодоступні матеріали: сайт Вищої ради правосуддя (hcj.gov.ua), відкриті дані ВРП (data.gov.ua), ЄДРСР. Історію справи (ланцюжки ДП → ВРП → ВП ВС) встановлено автоматично за номерами рішень; короткий зміст підготовлено автоматизовано.`,
  async load() {
    const d = await getJSON("/ua/dani.json");
    this.M = d.meta || {};
    // старі адреси (записи, перенесені за реєстром виправлень): #ua?id=<старий id> відкриває чинний запис,
    // а пошук за старим номером знаходить його (аудит Judex, другий раунд, § 3)
    this.PER = {}; this.STARI = {};
    try { this.PER = (await getJSON("/ua/perenapravlennia.json")).perenapravlennia || {}; } catch (e) { this.PER = {}; }
    for (const [old, v] of Object.entries(this.PER)) (this.STARI[v.do] = this.STARI[v.do] || []).push(old);
    if (this.st && this.st.id && this.PER[this.st.id]) { this.pereneseno = this.st.id; this.st.id = this.PER[this.st.id].do; }
    const kv = this.filters.find(f => f.k === "kv");
    kv.list = Object.keys(this.M.kvalifikatsii || {}).map(k => k + " ч. 1 ст. 106");
    return {records: d.rishennia || [], updated: (d.meta || {}).onovleno, meta: d.meta || {}};
  },
  id: r => r.id, date: r => r.d,
  // основний лічильник — дисциплінарні акти по суті; тип постанови ВП ВС переважно визначено за текстом, спосіб — у ptd картки;
  // запис без pt не відноситься до «по суті» автоматично (раунд 3)
  countIf: r => r.o !== "ВП ВС" || r.pt === "по суті",
  pidkazka: T => ["Лічильник — дисциплінарні акти по суті (без процесуальних, додаткових і кадрових постанов ВП ВС); тип постанов визначено переважно за текстом, спосіб — на картці.",
    "У підрахунку враховано справи щодо прокурорів: " + T.all.filter(r => r.o === "ВРП" && /прокурор/i.test(r.t || "")).length + ".",
    "Перевірено: " + fmt(T.M.onovleno || ""),
    "Останні акти: " + Object.entries(T.M.ostannii_akt || {}).filter(([, d]) => d).map(([o, d]) => (ORG_SH[o] || o) + " — " + fmt(d)).join("; "),
    ...(T.M.prohalyny || []).map(p => "Прогалина: " + p.data + " — " + p.opys)].join("\n"),
  text: r => [r.t, r.n, arr(r.vo).map(u => u.n + " " + (u.nn || "")).join(" "), r.pr, r.s, r.rez, (TAB_UA.STARI[r.id] || []).map(i => i.split(":").slice(1).join(" ")).join(" "), (r.poz || []).join(" "), (r.stj || []).join(" "), (r.rz || []).join(" "), [...(r.kv || []), ...(r.kvz || []), ...(r.kvr || [])].join(" "), (r.tm || []).map(t => (TAB_UA.M.temy || {})[t] || t).join(" ")].join(" "),
  filters: [
    {k: "org", label: "Орган", type: "chips", get: r => [r.o], name: v => ORG_SH[v] || v, def: [], order: "key"},
    {k: "typ", label: "Вид акта", type: "chips", get: r => [r.o !== "ВП ВС" ? "по суті" : (r.pt || "не визначено")], name: v => PT_UA[v] || v,
      def: [], order: "list", list: ["по суті", "процесуальна", "додаткова", "кадрова", "не визначено"]},
    {k: "rez", label: "Результат", get: r => r.rs ? [r.rs] : [], all: "Будь-який результат", order: "list",
      list: ["притягнуто до відповідальності", "змішане: частину суддів притягнуто, щодо інших відмовлено", "відмовлено у притягненні", "рішення ДП залишено без змін", "рішення ДП змінено",
        "рішення ДП скасовано частково", "рішення ДП скасовано", "рішення ВРП залишено без змін", "рішення ВРП скасовано частково",
        "рішення ВРП скасовано", "ухвалу залишено без змін", "ухвалу скасовано", "інше"]},
    {k: "stj", label: "Стягнення", get: r => (r.stj || []).map(stjBase), all: "Будь-яке стягнення", order: "list",
      list: ["попередження", "догана", "сувора догана", "тимчасове відсторонення", "переведення до суду нижчого рівня", "звільнення"]},
    {k: "kv", label: "Підстава відкриття (ч. 1 ст. 106 Закону)", get: r => r.kv || [], name: kvName, all: "Будь-яка підстава", order: "list", list: []},
    {k: "tema", label: "Тема", get: r => r.tm || [], name: v => (TAB_UA.M.temy || {})[v] || v, all: "Усі теми", order: "key"},
    {k: "per", label: "Перегляд вищим органом", get: r => { const p = uaPereh(r, TAB_UA.byId); return p ? [p] : []; }, all: "Будь-який", order: "freq"},
    {k: "sud", label: "Суд", get: r => r.s ? [r.s] : [], all: "Усі суди", order: "freq"},
  ],
  toggles: [{k: "lanc", label: "Лише оскаржені (ВРП, ВП ВС)", test: r => !!((Array.isArray(r.vrp) && r.vrp.length) || r.vp || (r.vpx || []).length)},
    {k: "povt", label: "Із повторним розглядом після скасування ВП ВС", test: r => !!r.povt}],
  sorts: [{k: "date", label: "Спершу новіші рішення", key: r => (r.d || "") + r.id},
    {k: "added", label: "Спершу останні додані", key: r => addedKey(r.a, r.d) + r.id}],
  charts: [{label: "Рішення за роками", filter: "rik", type: "col"}, {label: "Застосовані стягнення", filter: "stj", type: "bar", top: 6},
    {label: "Найчастіші теми", filter: "tema", type: "bar", top: 10}],
  card(r, ps, T) {
    const by = T.byId, M = T.M || {};
    const chain = [];
    if (r.dp) chain.push(`<div>Рішення Дисциплінарної палати: ${uaLink(T, r.dp)}</div>`);
    else if (r.dpn) chain.push(`<div>Рішення Дисциплінарної палати: № ${esc(r.dpn)} <span class="note">(у реєстрі не знайдено)</span></div>`);
    (Array.isArray(r.vrp) ? r.vrp : []).forEach(id => { const v = by.get(id); chain.push(`<div>Рішення ВРП: ${uaLink(T, id)}${v ? " — " + esc(v.v) + ", " + fmt(v.d) : ""}</div>`); });
    if (typeof r.vrp === "string") { const v = by.get(r.vrp); chain.push(`<div>Рішення ВРП, що переглядалось: ${uaLink(T, r.vrp)}${v ? ", " + fmt(v.d) : ""}</div>`); if (v && v.dp) chain.push(`<div>Рішення Дисциплінарної палати: ${uaLink(T, v.dp)}</div>`); }
    for (const id of [].concat(r.vp || [])) { const v = by.get(id); chain.push(`<div>Постанова ВП ВС: ${uaLink(T, id, v ? v.n + ", " + fmt(v.d) : "")}${v && v.dv ? " — рішення ВРП " + esc(v.dv) : ""}</div>`); }
    if (r.dpx) chain.push(`<div>Рішення Дисциплінарної палати: ${uaLink(T, r.dpx)}</div>`);
    if (r.dod) { const v = by.get(r.dod); chain.push(`<div>Додаткова до постанови ВП ВС: ${uaLink(T, r.dod, v ? v.n + ", " + fmt(v.d) : "")}</div>`); }
    (r.zg || []).forEach(id => chain.push(`<div>Згадано, не переглядається: ${uaLink(T, id)}</div>`));
    (r.vpx || []).forEach(id => { const v = by.get(id); chain.push(`<div>Постанова ВП ВС: ${uaLink(T, id, v ? v.n + ", " + fmt(v.d) : "")}</div>`); });
    const opysky = arr(r.vo).map(u => `<div>Описку виправлено ухвалою ${u.u ? linkA(u.u, "№ " + esc(u.n)) : "№ " + esc(u.n)} від ${fmt(u.d)}${u.nn ? ` <span class="note">(у відкритих даних ВРП рішення має помилковий номер ${esc(u.nn)})</span>` : ""}</div>`).join("");
    const docs = [r.hcj && linkA(r.hcj, "Сторінка рішення на hcj.gov.ua"), r.hcjf && linkA(r.hcjf, "Текст рішення (hcj.gov.ua)"),
      r.edrsr && linkA(r.edrsr, "Текст постанови в ЄДРСР"),
      ...(r.od || []).map((u, i) => linkA(u, `Окрема думка${r.od.length > 1 ? " " + (i + 1) : ""} (${u.includes("reyestr.court.gov.ua") ? "ЄДРСР" : "hcj.gov.ua"})`))].filter(Boolean).map(x => `<div>${x}</div>`).join("");
    return {
      date: fmt(r.d), title: hlp(r.t, ps),
      badges: `<span class="b">${esc(ORG_SH[r.o] || r.o)}</span>` + (r.rs ? `<span class="b ${RZ_UA(r.rs)}">${esc(r.rs)}</span>` : "")
        + (arr(r.vo).length ? `<span class="b oth" title="Є ухвала про виправлення описки">описку виправлено</span>` : "")
        + (r.zm && !String(r.rs || "").startsWith("змішане") ? `<span class="b good" title="Змішане рішення: щодо інших суддів відмовлено у притягненні">щодо інших — відмова</span>` : "")
        + (r.o === "ВП ВС" && r.pt !== "по суті" ? `<span class="b oth">${esc(PT_UA[r.pt] || r.pt || "тип не визначено")}</span>` : "")
        + (r.stj || []).map(v => `<span class="b">${esc(v)}</span>`).join("")
        + (r.kv || []).map(v => `<span class="b g">${esc(v.replace(" ч. 1 ст. 106", ""))}</span>`).join("") + `<span class="b g">№ ${esc(r.n)}</span>`,
      lead: r.rez || "",
      body: (T.pereneseno && TAB_UA.PER[T.pereneseno] && TAB_UA.PER[T.pereneseno].do === r.id ? `<div class="note">Запис ${esc(T.pereneseno)} перенесено сюди: ${esc(TAB_UA.PER[T.pereneseno].prychyna || "")}</div>` : "")
        + `<h4>Рішення</h4><div class="docs"><div>${esc(ORG_UA[r.o] || r.o)}, ${r.o === "ВП ВС" ? "постанова" : "рішення"} від ${fmt(r.d)} № ${esc(r.n)}${r.pr ? " (провадження № " + esc(r.pr) + ")" : ""}</div>${r.s ? `<div>Суд: ${esc(r.s)}</div>` : ""}${opysky}</div>`
        + (r.rs || (r.rz || []).length ? `<h4>Результат</h4><p>${esc(uaRez(r))}</p>` : "")
        + (r.rez ? `<h4>Короткий зміст</h4><p>${hlp(r.rez, ps)}</p>` : "")
        + ((r.osoby || []).length ? `<h4>Результати щодо суддів</h4><ul>${r.osoby.map(x => `<li>${esc(x.o)} — ${esc(x.diia)}${x.stj ? ": " + esc(x.stj) : ""}${x.doplaty && x.doplaty !== "так" ? " (позбавлення доплат: " + esc(x.doplaty) + ")" : ""}</li>`).join("")}</ul>` : "")
        + ((r.stj || []).length ? `<h4>Стягнення</h4><p>${esc(r.stj.join("; "))}${STJD_UA[r.stjd] ? ` <span class="note">(${esc(STJD_UA[r.stjd])})</span>` : ""}</p>` : "")
        + (r.o === "ВРП" && r.rpd ? `<div class="note">Результат перегляду — ${esc(r.rpd === "текст рішення ВРП" ? "з тексту рішення ВРП щодо кожного судді" : "за назвою рішення ВРП")}.</div>` : "")
        + (r.o === "ВП ВС" ? `<div class="note">Тип постанови: ${esc(PT_UA[r.pt] || r.pt || "не визначено")}${r.ptd ? " — " + esc(PTD_UA[r.ptd] || r.ptd) : ""}.</div>` : "")
        + (r.pred ? `<h4>Предмет оскарження</h4><p>${r.predu ? linkA(r.predu, "рішення " + esc(r.pred_org || "ВРП") + " № " + esc(r.pred)) : "рішення " + esc(r.pred_org || "ВРП") + " № " + esc(r.pred)}</p>` : "")
        + ((r.poz || []).length ? `<h4>Ключові позиції</h4><ul>${r.poz.map(p => `<li>${hlp(p, ps)}</li>`).join("")}</ul>` : "")
        + KV_GR.filter(([k]) => (r[k] || []).length).map(([k, h, n]) => `<h4>${esc(h)} (ч. 1 ст. 106 Закону «Про судоустрій і статус суддів»)</h4><ul>${r[k].map(v => `<li>${esc(kvName(v))}</li>`).join("")}</ul>${n ? `<div class="note">${esc(n)}</div>` : ""}`).join("")
        + ((r.tm || []).length ? `<h4>Теми</h4><p>${esc(r.tm.map(t => (M.temy || {})[t] || t).join(" · "))}</p>` : "")
        + ((r.lan || []).length > 1 ? `<h4>Історія справи${r.povt ? " (повторний розгляд після скасування ВП ВС)" : ""}</h4><ol class="docs ist">${r.lan.map(id => {
            const v = by.get(id); if (!v) return "";
            const nm = `${ORG_SH[v.o] || v.o}, ${fmt(v.d)} № ${v.n}`;
            return `<li>${id === r.id ? `<b>${esc(nm)}</b> (це рішення)` : uaLink(T, id, nm)}${v.rs ? " — " + esc(v.rs) : ""}${(v.stj || []).length ? "; " + esc(v.stj.join(", ")) : ""}</li>`;
          }).join("")}</ol><div class="note">Встановлено автоматично за номерами рішень у назвах і текстах.</div>`
          : chain.length ? `<h4>Ланцюжок перегляду</h4><div class="docs">${chain.join("")}<div class="note">Встановлено автоматично за номером рішення в назві чи тексті.</div></div>` : "")
        + (docs ? `<h4>Документи</h4><div class="docs">${docs}</div>` : "")
    };
  },
  cite: r => `${ORG_UA[r.o] || r.o}, ${r.o === "ВП ВС" ? "постанова" : "рішення"} від ${fmt(r.d)} № ${r.n}${r.pr ? " (провадження № " + r.pr + ")" : ""} — ${r.t}${r.hcj || r.edrsr ? " " + (r.hcj || r.edrsr) : ""}`
};

function kvName(v) {
  const k = String(v || "").replace(" ч. 1 ст. 106", ""), t = ((TAB_UA.M || {}).kvalifikatsii || {})[k];
  return t ? `${k} — ${t}` : k;
}

function uaRez(r) {
  const extra = (r.rz || []).filter(x => !(r.rs || "").includes(x) && !/^(притягнуто|відмовлено у притягненні|залишено без змін|скасовано|змінено|рішення залишено без змін|рішення скасовано)$/.test(x));
  return [r.rs + (r.zm && !String(r.rs || "").startsWith("змішане") ? " (щодо інших суддів — відмовлено у притягненні)" : ""), ...extra].filter(Boolean).join("; ");
}

function stjBase(v) {
  v = String(v || "");
  if (v.startsWith("тимчасове відсторонення")) return "тимчасове відсторонення";
  if (v.includes("переведення")) return "переведення до суду нижчого рівня";
  if (v.includes("звільнення")) return "звільнення";
  return v;
}

const TABS = [TAB_K, TAB_VC, TAB_D, TAB_CJ, TAB_VS, TAB_UA];

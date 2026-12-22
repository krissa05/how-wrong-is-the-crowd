/* How wrong is the crowd? — dashboard logic.
   Data: json/summary.json, json/insights.json, json/bets.json, json/hours_<month>.json (made by src/export_web.py);
   the same files for Ethereum in json/eth/. */

const DESIGN = "2026-03", POOLS = ["all", "holdout"];
// optionTrades: Deribit option trades used over the eight months (see the paper's data section)
const COINS = { btc: { name: "Bitcoin", dir: "json/", optionTrades: "3.3m" }, eth: { name: "Ethereum", dir: "json/eth/", optionTrades: "1.6m" } };
const coin = () => COINS[state.coin].name;
const designed = () => state.coin === "btc";                 // only Bitcoin's March was used to design the test
const monthName = m => m === "all" ? "all months" : m === "holdout" ? "the holdout months"
  : new Date(m + "-15T00:00:00Z").toLocaleDateString("en-GB", { timeZone: "UTC", month: "long", year: "numeric" });
const monthShort = m => new Date(m + "-15T00:00:00Z").toLocaleDateString("en-GB", { timeZone: "UTC", month: "short", year: "2-digit" }).replace(" ", " ’");
const monthList = () => Object.keys(S).filter(m => !POOLS.includes(m)).sort();
const WINDOWS = { day: "Day", week: "Week", month: "Month", deadline: "Long-dated" };
const state = { coin: "btc", pick: "all", month: "all", kind: "all", window: "month", bet: null, hover: null, calcKind: "reach" };
let S, INS, BETS, HOURS = {};
const DATA = {};
const $ = id => document.getElementById(id);

// ---------- small helpers ----------
const pct = (x, d = 1) => (x == null ? "–" : (100 * x).toFixed(d) + "%");
const pts = (x, d = 1) => (x == null ? "–" : x.toFixed(d));
const usd = x => "$" + Math.round(x).toLocaleString("en-US");
const chance = x => (x == null ? "–" : x < 1 ? x.toFixed(1) + "%" : x < 10 ? x.toFixed(1) + "%" : Math.round(x) + "%");
const cents = x => (x == null ? "–" : (x < 10 ? x.toFixed(1) : Math.round(x)) + "¢");
const utc = ms => {
  const d = new Date(ms);
  return d.toLocaleString("en-GB", { timeZone: "UTC", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) + " UTC";
};
const day = ms => new Date(ms).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "short" });
const iv = key => S[state.month].intervals[key];
function nice(max) {
  for (const n of [4, 8, 12, 20, 40, 60, 80, 100]) if (max <= n) return n;
  return 100;
}

function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
function theme() {
  return { crowd: css("--crowd"), opt: css("--opt"), yes: css("--yes"), ref: css("--ref"), text: css("--text"),
           muted: css("--muted"), faint: css("--faint"), line: css("--line"), panel: css("--panel"),
           panel2: css("--panel-2"), gold: css("--gold"), cell: css("--cell"), rose: css("--rose"), dark: document.documentElement.dataset.theme === "dark" };
}
let T = theme();

function vl(spec) {
  return {
    $schema: "https://vega.github.io/schema/vega-lite/v5.json", background: null, width: "container", autosize: { type: "fit-x", contains: "padding" },
    config: {
      font: "Plus Jakarta Sans", view: { stroke: null },
      axis: { labelColor: T.muted, titleColor: T.muted, domainColor: T.line, tickColor: T.line, gridColor: T.line,
              labelFontSize: 11.5, titleFontSize: 11.5, titleFontWeight: 500, labelPadding: 6, gridOpacity: 0.7 },
      legend: { disable: true }, text: { font: "Plus Jakarta Sans", fontSize: 11.5, color: T.text },
      tooltipFormat: {}
    },
    ...spec,
  };
}
const embedded = {};
async function draw(id, spec) {
  if (embedded[id]) embedded[id].finalize();
  const res = await vegaEmbed("#" + id, vl(spec), { actions: false, renderer: "svg" });
  embedded[id] = res;
  return res.view;
}

// ---------- the chance ruler (signature element) ----------
function ruler(el, o) {
  // o: {max, limits:[lo,hi]|null, models:[lo,hi]|null, crowd, crowdLabel, marks:[{v,label}]}
  const max = o.max || 100, at = v => (100 * Math.max(0, Math.min(max, v))) / max;
  const ticks = [0, max / 4, max / 2, (3 * max) / 4, max];
  let h = '<div class="track"></div>';
  if (o.limits) h += `<div class="band limits" style="left:${at(o.limits[0])}%;width:${Math.max(0.6, at(o.limits[1]) - at(o.limits[0]))}%"></div>`;
  if (o.models) h += `<div class="band models" style="left:${at(o.models[0])}%;width:${Math.max(0.6, at(o.models[1]) - at(o.models[0]))}%"></div>`;
  for (const m of o.marks || []) h += `<div class="mark" style="left:${at(m.v)}%">${m.label ? `<span>${m.label}</span>` : ""}</div>`;
  if (o.crowd != null) h += `<div class="pin" style="left:${at(o.crowd)}%"><span>${o.crowdLabel ?? chance(o.crowd)}</span></div>`;
  if (!o.noTicks) h += ticks.map(t => `<div class="tick" style="left:${at(t)}%">${+t.toFixed(1)}%</div>`).join("");
  if (max < 100 && !o.noTicks) h += `<div class="zoom">zoomed to 0–${max}%</div>`;
  if (el.dataset.ready && !o.rebuild) {
    // move existing pieces so the transition animates
    const tmp = document.createElement("div"); tmp.innerHTML = h;
    const pairs = [".band.limits", ".band.models", ".pin"];
    let same = pairs.every(s => !!el.querySelector(s) === !!tmp.querySelector(s)) &&
               el.querySelectorAll(".mark").length === tmp.querySelectorAll(".mark").length &&
               el.querySelector(".zoom")?.textContent === tmp.querySelector(".zoom")?.textContent;
    if (same) {
      for (const s of pairs) { const a = el.querySelector(s), b = tmp.querySelector(s); if (a) { a.style.cssText = b.style.cssText; a.innerHTML = b.innerHTML; } }
      el.querySelectorAll(".mark").forEach((a, i) => { const b = tmp.querySelectorAll(".mark")[i]; a.style.cssText = b.style.cssText; a.innerHTML = b.innerHTML; });
      el.querySelectorAll(".tick").forEach((a, i) => { const b = tmp.querySelectorAll(".tick")[i]; if (b) a.textContent = b.textContent; });
      return;
    }
  }
  el.innerHTML = h; el.dataset.ready = 1;
}
function rulerMax(...vals) { return nice(Math.max(4, ...vals.filter(v => v != null)) * 1.15); }

function verdict(row) {
  if (row.l) return { cls: "v-proof", text: "Outside the model-free limits: provably mispriced" };
  if (row.v > 0) return { cls: "v-high", text: "Priced higher than realistic models allow" };
  if (row.v < 0) return { cls: "v-low", text: "Priced lower than realistic models allow" };
  if (row.market > row.band_high + 0.05 || row.market < row.band_low - 0.05) return { cls: "v-fair", text: "Just outside the models, but within trading costs" };
  return { cls: "v-fair", text: "In line with realistic models" };
}

// ---------- data ----------
async function getJSON(p) { const r = await fetch(p); if (!r.ok) throw new Error(p + " " + r.status); return r.json(); }
async function hours(month, c = state.coin) {
  const key = c + "|" + month;
  if (!HOURS[key]) HOURS[key] = await getJSON(`${COINS[c].dir}hours_${month}.json`);
  return HOURS[key];
}
async function loadCoin(c) {
  if (!DATA[c]) {
    const d = COINS[c].dir;
    const [s, ins, bets] = await Promise.all([getJSON(d + "summary.json"), getJSON(d + "insights.json"), getJSON(d + "bets.json")]);
    DATA[c] = { S: s, INS: ins, BETS: bets };
  }
  state.coin = c;
  ({ S, INS, BETS } = DATA[c]);
}
function rowsFor(series) {
  return series.t.map((t, i) => ({
    H: t * 3600e3, spot: series.spot[i], v: series.v[i], l: series.l[i], market: series.market[i], lower: series.lower[i],
    upper: series.upper[i], band_low: series.band_low[i], band_high: series.band_high[i], simple: series.simple[i], full: series.full[i],
  }));
}
const betById = (id, month = state.month) => BETS.find(b => b.condition_id === id && b.month === month);

// ---------- hero ----------
async function hero() {
  const h = await hours("2026-03", "btc");                    // the opening example is always a Bitcoin bet
  // a bet in the middle of the price range, at an hour the crowd sits above the models
  let best = null;
  for (const b of DATA.btc.BETS.filter(b => b.month === "2026-03" && b.window === "month" && b.hours > 200)) {
    const r = rowsFor(h[b.condition_id]);
    r.forEach((x, i) => {
      if (x.v > 0 && x.market > 25 && x.market < 60 && x.lower != null) {
        const score = (x.market - x.band_high) - Math.abs(x.market - 42) / 10;
        if (!best || score > best.score) best = { score, b, x };
      }
    });
  }
  const { b, x } = best;
  const v = verdict(x);
  $("demo").innerHTML = `
    <div class="when">A real bet, ${utc(x.H)}</div>
    <div class="q">${b.title}</div>
    <div class="price-line"><span class="big">${Math.round(x.market)}¢</span>
      <span class="explain">The bet pays $1, so the crowd is giving it about a <b>${Math.round(x.market)}% chance</b>.</span></div>
    <div class="ruler" id="heroRuler"></div>
    <dl class="says">
      <div><dt>Realistic models</dt><dd>${chance(x.band_low)}–${chance(x.band_high)}</dd></div>
      <div><dt>Options allow</dt><dd>${chance(x.lower)}–${chance(x.upper)}</dd></div>
      <div><dt>Textbook</dt><dd>${chance(x.simple)}</dd></div>
    </dl>
    <div class="verdict ${v.cls}"><i></i>${v.text}, but inside what options allow. Suspicious, not provable.</div>
    <p class="spark-l">This bet across March: crowd (copper) against the realistic models (jade)</p>
    <div class="chart" id="heroSpark"></div>`;
  const rows = rowsFor(h[b.condition_id]);
  draw("heroSpark", {
    height: 120, data: { values: rows },
    encoding: { x: { field: "H", type: "temporal", scale: { type: "utc" }, axis: { labelExpr: "utcFormat(datum.value, '%d %b')", grid: false, tickCount: 5, labelAngle: 0 }, title: null } },
    layer: [
      { mark: { type: "area", color: T.opt, opacity: 0.5, interpolate: "step-after" },
        encoding: { y: { field: "band_low", type: "quantitative", title: null, axis: { labelExpr: "datum.value + '%'", tickCount: 3 } }, y2: { field: "band_high" } } },
      { mark: { type: "line", color: T.crowd, strokeWidth: 2 }, encoding: { y: { field: "market", type: "quantitative" } } },
      { data: { values: [x] }, mark: { type: "point", filled: true, size: 70, color: T.crowd, stroke: T.panel, strokeWidth: 2 },
        encoding: { y: { field: "market", type: "quantitative" } } },
    ],
  });
  const el = $("heroRuler");
  ruler(el, { max: 100, crowd: 0, limits: [0, 0], models: [0, 0], marks: [{ v: 0, label: "" }], rebuild: true });
  requestAnimationFrame(() => setTimeout(() => ruler(el, { max: 100, crowd: x.market, crowdLabel: `Crowd ${Math.round(x.market)}%`,
    limits: [x.lower, x.upper], models: [x.band_low, x.band_high], marks: [{ v: x.simple, label: "Textbook" }] }), 120));
}

function guide() {
  ruler($("g1"), { max: 100, crowd: 30, crowdLabel: "30¢ = 30%", rebuild: true });
  ruler($("g2"), { max: 100, crowd: 30, crowdLabel: "Crowd 30%", limits: [12, 58], rebuild: true });
  ruler($("g3"), { max: 100, crowd: 30, crowdLabel: "Crowd 30%", limits: [12, 58], models: [22, 27], marks: [{ v: 19, label: "Textbook" }], rebuild: true });
}

function facts() {
  const a = S.all, n = monthList().length;
  $("facts").innerHTML = [
    [a.bets.toLocaleString("en-US"), `${coin()} bets`],
    [a.bet_hours.toLocaleString("en-US"), "bet-hours checked"],
    [COINS[state.coin].optionTrades, "option trades"],
    [n, designed() ? `months, ${n - 1} held back` : "months, all held back"],
  ].map(([n, l]) => `<div><b>${n}</b><span>${l}</span></div>`).join("");
}

// ---------- headline numbers ----------
function stats() {
  const s = S[state.month], i = s.intervals;
  const ci = (k, f) => `95% interval ${f(i[k][1])} to ${f(i[k][2])}`;
  const tiles = [
    [pts(s.gap_simple_pts) + " pts", "Gap from the textbook", "What earlier studies call mispricing: average distance from the formula, in cents per $1.", ci("headline | average gap from simple formula (pts)", x => x.toFixed(1))],
    [pts(s.certainly_real_pts, 3) + " pts", "Gap that is provably real", "How far prices sit outside what options allow, after costs. Essentially zero.", ci("headline | average gap certainly real (pts)", x => x.toFixed(3))],
    [pct(s.outside_models), "Outside realistic models", "Share of bet-hours the three models call mispriced, after costs.", ci("headline | outside realistic models", x => pct(x))],
    [pct(s.outside_limits), "Provably mispriced", "Share of bet-hours outside the model-free limits, after costs.", ci("headline | outside model-free limits", x => pct(x))],
  ];
  $("stats").innerHTML = tiles.map(([n, l, d, c], k) => `<div class="kpi t${k + 1}"><div class="l"><i></i>${l}</div><div class="n">${n.replace(/ pts$/, "<small>pts</small>")}</div><div class="d">${d}</div><div class="ci">${c}</div></div>`).join("");
}

function ladder() {
  const L = INS[state.month].ladder;
  const rows = [
    { test: "Textbook formula", share: L.off_simple, ci: null, note: "what earlier studies use" },
    { test: "Black–Scholes", share: L.off_bs, ci: iv("headline | off Black-Scholes"), note: "one fixed volatility" },
    { test: "Realistic models", share: L.outside_models, ci: iv("headline | outside realistic models"), note: "Heston, Bates, local vol" },
    { test: "No model, options only", share: L.outside_limits, ci: iv("headline | outside model-free limits"), note: "provable" },
  ].map((r, k) => ({ ...r, k, lo: r.ci ? r.ci[1] : null, hi: r.ci ? r.ci[2] : null, label: pct(r.share), lx: Math.max(r.share, r.ci ? r.ci[2] : 0) }));
  $("ladderTake").textContent = `From ${pct(L.off_simple, 0)} “mispriced” to ${pct(L.outside_limits)}, as the assumptions fall away`;
  const y = { field: "test", type: "nominal", sort: rows.map(r => r.test), title: null, axis: { labelFontSize: 12.5, labelColor: T.text, labelLimit: 200, minExtent: 150 } };
  draw("ladder", {
    height: 230, data: { values: rows },
    encoding: { y },
    layer: [
      { mark: { type: "bar", cornerRadiusEnd: 4, height: 22 },
        encoding: { x: { field: "share", type: "quantitative", axis: { format: "%", tickCount: 5 }, title: null, scale: { domain: [0, Math.max(0.6, ...rows.map(r => r.lx + 0.08))] } },
                    color: { condition: { test: "datum.k === 3", value: T.crowd }, value: T.opt },
                    tooltip: [{ field: "test", title: "Test" }, { field: "label", title: "Mispriced" }, { field: "note", title: "Means" }] } },
      { mark: { type: "rule", strokeWidth: 2, color: T.text, opacity: 0.55 }, encoding: { x: { field: "lo", type: "quantitative" }, x2: { field: "hi" } } },
      { mark: { type: "text", align: "left", dx: 8, fontWeight: 600, fontSize: 13 },
        encoding: { x: { field: "lx", type: "quantitative" }, text: { field: "label" } } },
    ],
  });
}

function direction() {
  const d = INS[state.month].direction, n = d.too_high + d.too_low + d.inside;
  const raw = [["Too high", d.too_high], ["Too low", d.too_low], ["In line", d.inside]].map(([k, c]) => ({ k, c, x: (100 * c) / n }));
  // largest remainder so the waffle has exactly 100 squares
  const fl = raw.map(r => ({ ...r, f: Math.floor(r.x) }));
  let left = 100 - fl.reduce((a, r) => a + r.f, 0);
  [...fl].sort((a, b) => (b.x - b.f) - (a.x - a.f)).forEach(r => { if (left > 0) { r.f++; left--; } });
  const cells = []; let i = 0;
  for (const r of fl) for (let j = 0; j < r.f; j++, i++) cells.push({ col: i % 10, row: Math.floor(i / 10), k: r.k, share: pct(r.c / n) });
  const tooHighShare = d.too_high / (d.too_high + d.too_low);
  $("dirTake").textContent = `Out of every 100 bet-hours, ${fl[0].f} look too high and ${fl[1].f} too low`;
  $("dirFoot").textContent = `Of the bet-hours outside the model range, ${pct(tooHighShare, 0)} are priced too high (95% interval ${pct(iv("headline | share of band violations that are too high")[1], 0)} to ${pct(iv("headline | share of band violations that are too high")[2], 0)}).`;
  draw("direction", {
    height: 210, data: { values: cells },
    mark: { type: "square", size: 300, filled: true, cornerRadius: 3 },
    encoding: {
      x: { field: "col", type: "ordinal", axis: null }, y: { field: "row", type: "ordinal", axis: null },
      color: { field: "k", type: "nominal", scale: { domain: ["Too high", "Too low", "In line"], range: [T.crowd, T.opt, T.cell] } },
      tooltip: [{ field: "k", title: "Crowd vs models" }, { field: "share", title: "Share of bet-hours" }],
    },
  }).then(() => {
    const key = document.createElement("div"); key.className = "key"; key.style.marginTop = "10px";
    key.innerHTML = fl.map(r => `<span><i class="sw" style="background:${r.k === "Too high" ? T.crowd : r.k === "Too low" ? T.opt : T.cell};width:12px;height:12px;border-radius:3px"></i>${r.k}: ${pct(r.c / n)}</span>`).join("");
    $("direction").appendChild(key);
  });
}

// "September, October and May": month names joined the way a person would write them
const nameList = ms => { const w = ms.map(m => monthName(m).split(" ")[0]); return w.length < 2 ? w.join("") : `${w.slice(0, -1).join(", ")} and ${w[w.length - 1]}`; };

// Which way the months lean, naming the smaller group so the sentence stays short
function leanText(ms, low) {
  const high = ms.filter(m => !low.includes(m));
  if (!low.length) return "The crowd leans too high each time";
  if (!high.length) return "The crowd leans too low each time";
  return low.length <= high.length ? `But the direction changes: ${nameList(low)} leaned too low` :
    `But the direction changes: most months leaned too low, while ${nameList(high)} leaned too high`;
}

// The share outside the models in every month, split by direction. Click a month to open it.
function months() {
  const ms = monthList(), rows = ms.flatMap(m => {
    const d = INS[m].direction, n = d.too_high + d.too_low + d.inside, base = { m, label: monthShort(m), limits: pct(S[m].outside_limits), hours: n };
    return [{ ...base, side: "Too high", s: d.too_high / n }, { ...base, side: "Too low", s: -d.too_low / n }];
  });
  const worst = Math.max(...ms.map(m => S[m].outside_limits));
  const low = ms.filter(m => INS[m].direction.too_low > INS[m].direction.too_high);
  $("monthsSub").textContent = "Share of bet-hours priced above (copper) or below (jade) all three realistic models, after costs. " +
    (designed() ? "Only March was used to design the test." : "No Ethereum month was used to design the test.") + " Click a month to open it.";
  $("monthsTake").textContent = `In every month, about ${pct(worst)} or less is provable. ` +
    leanText(ms, low);
  const x = { field: "label", type: "ordinal", sort: ms.map(monthShort), title: null, axis: { labelAngle: 0, labelColor: T.text, labelFontSize: 12.5, labelOverlap: false, labelExpr: "width < 480 ? slice(datum.label, 0, 3) : datum.label" } };
  const top = Math.max(...rows.map(r => r.s)), bottom = Math.min(...rows.map(r => r.s));
  draw("months", {
    height: 220, data: { values: rows },
    layer: [
      { mark: { type: "bar", width: { band: 0.58 }, cornerRadius: 3, cursor: "pointer" },
        encoding: { x, y: { field: "s", type: "quantitative", stack: null, title: "← too low · too high →", scale: { domain: [bottom - 0.04, top + 0.04], nice: false }, axis: { labelExpr: "format(abs(datum.value), '.0%')", tickCount: 6, titlePadding: 14, minExtent: 34 } },
                    color: { field: "side", type: "nominal", scale: { domain: ["Too high", "Too low"], range: [T.crowd, T.opt] } },
                    opacity: { condition: { test: `${POOLS.includes(state.month)} || datum.m === '${state.month}'`, value: 1 }, value: 0.4 },
                    tooltip: [{ field: "label", title: "Month" }, { field: "side", title: "Crowd vs models" }, { field: "s", title: "Share of bet-hours", format: ".1%" },
                              { field: "limits", title: "Provably mispriced" }, { field: "hours", title: "Bet-hours", format: "," }] } },
      { mark: { type: "rule", color: T.muted }, encoding: { y: { datum: 0 } } },
      { transform: [{ filter: "datum.side === 'Too high'" }], mark: { type: "text", dy: -8, fontWeight: 600 }, encoding: { x, y: { field: "s", type: "quantitative" }, text: { field: "s", format: ".0%" } } },
      { transform: [{ filter: "datum.side === 'Too low'" }, { calculate: "-datum.s", as: "a" }], mark: { type: "text", dy: 10, fontWeight: 600 }, encoding: { x, y: { field: "s", type: "quantitative" }, text: { field: "a", format: ".0%" } } },
    ],
  }).then(view => view.addEventListener("click", (_, item) => { if (item && item.datum && item.datum.m) setMonth(item.datum.m); }));
}

// ---------- explorer ----------
function fillWindows() {
  const here = BETS.filter(b => b.month === state.month && (state.kind === "all" || b.kind === state.kind));
  const ws = Object.keys(WINDOWS).filter(w => here.some(b => b.window === w));
  if (!ws.includes(state.window)) state.window = ws.includes("month") ? "month" : ws[0];
  $("windowPick").innerHTML = ws.map(w => `<option value="${w}" ${w === state.window ? "selected" : ""}>${WINDOWS[w]} (${here.filter(b => b.window === w).length})</option>`).join("");
}
function betList() {
  return BETS.filter(b => b.month === state.month && b.window === state.window && (state.kind === "all" || b.kind === state.kind))
    .sort((a, b) => a.kind.localeCompare(b.kind) || a.level - b.level || a.end.localeCompare(b.end));
}
function fillBets(keep) {
  const list = betList();
  if (!keep || !list.some(b => b.condition_id === state.bet)) {
    const best = list.filter(b => b.hours >= 24).sort((a, b) => b.outside_models - a.outside_models)[0] || list[0];
    state.bet = best.condition_id;
  }
  const group = k => list.filter(b => b.kind === k).map(b => `<option value="${b.condition_id}" ${b.condition_id === state.bet ? "selected" : ""}>${b.title}${b.winner === "Yes" ? "  ✓ happened" : ""}</option>`).join("");
  $("betPick").innerHTML = ["reach", "dip"].filter(k => list.some(b => b.kind === k))
    .map(k => `<optgroup label="${k === "reach" ? "Reach a price" : "Dip to a price"}">${group(k)}</optgroup>`).join("");
}
async function chips() {
  const h = await hours(state.month);
  const all = BETS.filter(b => b.month === state.month && b.hours >= 48);
  const avg = b => { const m = h[b.condition_id].market; return m.reduce((a, x) => a + x, 0) / m.length; };
  const picks = [
    ["Most often too high", all.slice().sort((a, b) => b.outside_models - a.outside_models)[0]],
    ["A bet that happened", all.filter(b => b.winner === "Yes").sort((a, b) => b.hours - a.hours)[0]],
    ["A long shot", all.filter(b => b.window !== "deadline").map(b => [b, avg(b)]).filter(([, m]) => m > 1).sort((a, b) => a[1] - b[1])[0]?.[0]],
    ["A coin flip", all.map(b => [b, Math.abs(avg(b) - 50)]).sort((a, b) => a[1] - b[1])[0]?.[0]],
    ["Provably mispriced once", all.filter(b => b.outside_limits > 0).sort((a, b) => b.outside_limits - a.outside_limits)[0]],
  ].filter(([, b]) => b);
  $("chips").innerHTML = picks.map(([l, b]) => `<button class="chip" data-id="${b.condition_id}" title="${b.title}">${l}</button>`).join("");
}
function selectBet(id) {
  const b = betById(id);
  state.kind = "all"; $("kindPick").value = "all"; state.window = b.window; state.bet = id;
  fillWindows(); fillBets(true); drawBet();
}

async function drawBet() {
  const b = betById(state.bet), rows = rowsFor((await hours(state.month))[state.bet]);
  const endMs = Date.parse(b.end);
  rows.forEach(r => { r.when = utc(r.H); r.left = Math.max(0, (endMs - r.H) / 86400e3); });
  const outcome = b.winner === "Yes" ? "happened" : b.winner === "No" ? "did not happen" : "had not settled";
  $("betTitle").innerHTML = `${b.title} <span class="badge ${b.winner === "Yes" ? "yes" : b.winner === "No" ? "no" : "open"}" style="vertical-align:middle;margin-left:6px">It ${outcome}</span>`;
  const top = Math.max(...rows.flatMap(r => [r.market, r.band_high, r.simple, r.full]).filter(v => v != null));
  const ymax = Math.max(5, Math.min(100, Math.ceil(top * 1.25 / 5) * 5));
  const y = (field, title) => ({ field, type: "quantitative", title: title ?? null, scale: { domain: [0, ymax], clamp: true, nice: false },
                                 axis: title ? { labelExpr: "datum.value + '%'", tickCount: 5 } : undefined });
  const x = { field: "H", type: "temporal", title: null, scale: { type: "utc" },
              axis: { labelExpr: "utcFormat(datum.value, '%d %b')", grid: false, labelAngle: 0, tickCount: 7, labelOverlap: true } };
  const view = await draw("betChart", {
    height: 360, data: { values: rows }, encoding: { x },
    layer: [
      { mark: { type: "area", color: T.opt, opacity: T.dark ? 0.3 : 0.18, interpolate: "step-after" }, encoding: { y: y("lower", "Chance it happens"), y2: { field: "upper" } } },
      { mark: { type: "area", color: T.opt, opacity: 0.75, interpolate: "step-after" }, encoding: { y: y("band_low"), y2: { field: "band_high" } } },
      { mark: { type: "line", color: T.ref, strokeDash: [5, 4], strokeWidth: 1.5 }, encoding: { y: y("simple") } },
      { mark: { type: "line", color: T.crowd, strokeWidth: 2.2 }, encoding: { y: y("market") } },
      { params: [{ name: "hover", select: { type: "point", fields: ["H"], nearest: true, on: "pointerover", clear: false } }],
        mark: { type: "rule", color: T.muted, strokeWidth: 1 },
        encoding: { opacity: { condition: { param: "hover", empty: false, value: 0.7 }, value: 0 } } },
      { mark: { type: "point", color: T.crowd, filled: true, size: 80, stroke: T.panel, strokeWidth: 2.5 },
        encoding: { y: y("market"), opacity: { condition: { param: "hover", empty: false, value: 1 }, value: 0 } } },
    ],
  });
  view.addSignalListener("hover", (_, v) => {
    let t = v && v.H; if (Array.isArray(t)) t = t[0];
    const r = t != null && rows.find(r => r.H === +t);
    if (r) readout(b, r, rows);
  });
  readout(b, rows[rows.length - 1], rows, true);

  draw("verdictStrip", {
    height: 22, data: { values: rows },
    mark: { type: "rect" },
    encoding: {
      x: { field: "H", type: "temporal", scale: { type: "utc" }, axis: null },
      x2: { field: "H2" },
      color: { field: "vw", type: "nominal", scale: { domain: ["Crowd above models", "In line", "Crowd below models"], range: [T.crowd, T.line, T.opt] } },
      tooltip: [{ field: "when", title: "Hour" }, { field: "vw", title: "Verdict" }],
    },
    transform: [{ calculate: "datum.H + 3600000", as: "H2" }, { calculate: "datum.v > 0 ? 'Crowd above models' : datum.v < 0 ? 'Crowd below models' : 'In line'", as: "vw" }],
  });

  const lvl = [{ level: b.level, label: `Target ${usd(b.level)}` }];
  const lo = Math.min(b.level, ...rows.map(r => r.spot)), hi = Math.max(b.level, ...rows.map(r => r.spot));
  $("spotTitle").textContent = `${coin()}’s price against the bet’s target of ${usd(b.level)}. The bet ${b.kind === "reach" ? "pays if the blue line rises to" : "pays if the blue line falls to"} the dashed line.`;
  draw("spotChart", {
    height: 150,
    layer: [
      { data: { values: rows }, mark: { type: "line", color: T.opt, strokeWidth: 1.6 },
        encoding: { x, y: { field: "spot", type: "quantitative", title: null, scale: { domain: [lo * 0.985, hi * 1.015] }, axis: { format: "$,.0f", tickCount: 4 } },
                    tooltip: [{ field: "when", title: "Hour" }, { field: "spot", title: coin(), format: "$,.0f" }] } },
      { data: { values: lvl }, mark: { type: "rule", color: T.crowd, strokeDash: [5, 4], strokeWidth: 1.8 }, encoding: { y: { field: "level", type: "quantitative" } } },
      { data: { values: lvl }, mark: { type: "text", align: "right", dx: -2, dy: -8, color: T.crowd, fontWeight: 600 },
        encoding: { y: { field: "level", type: "quantitative" }, x: { value: { expr: "width" } }, text: { field: "label" } } },
    ],
  });

  const n = v => (v == null ? "" : v.toFixed(1));
  $("betTable").innerHTML = `<tr><th>Hour (UTC)</th><th>Crowd %</th><th>Models low</th><th>Models high</th><th>Limit low</th><th>Limit high</th><th>Textbook</th><th>${coin()}</th><th>Verdict</th></tr>` +
    rows.map(r => `<tr><td>${r.when}</td><td>${n(r.market)}</td><td>${n(r.band_low)}</td><td>${n(r.band_high)}</td><td>${n(r.lower)}</td><td>${n(r.upper)}</td><td>${n(r.simple)}</td><td>${r.spot.toLocaleString("en-US")}</td><td>${r.l ? "provably off" : r.v > 0 ? "high" : r.v < 0 ? "low" : "in line"}</td></tr>`).join("");
}

function readout(b, r, rows, latest) {
  const v = verdict(r);
  const share = rows.filter(x => x.v !== 0).length / rows.length;
  const max = rulerMax(r.market, r.band_high, r.simple, r.upper > 60 ? 0 : r.upper);
  const el = $("readout");
  if (!el.querySelector("#roRuler")) el.innerHTML = `<div class="when" id="roWhen"></div><div class="big" id="roBig"></div><div id="roSay" class="muted small"></div>
    <div class="ruler" id="roRuler"></div><dl id="roDl"></dl><div class="verdict" id="roV"></div><p class="hint">Move over the chart to change the hour.</p>
    <div class="outcome" id="roOut"></div>`;
  $("roWhen").textContent = (latest ? "Latest hour: " : "") + utc(r.H) + ` · ${r.left.toFixed(r.left < 2 ? 1 : 0)} days left`;
  $("roBig").textContent = `${chance(r.market)} chance`;
  $("roSay").textContent = `The crowd paid ${cents(r.market)} for a $1 payout.`;
  ruler($("roRuler"), { max, crowd: r.market, crowdLabel: chance(r.market), limits: r.lower != null ? [r.lower, Math.min(r.upper, max)] : null,
                        models: [r.band_low, r.band_high], marks: [{ v: r.simple, label: "" }] });
  const cell = (k, v) => `<div><dt>${k}</dt><dd>${v}</dd></div>`;
  $("roDl").innerHTML = cell("Realistic models", `${chance(r.band_low)}–${chance(r.band_high)}`) +
    cell("Options allow", r.lower == null ? "up to " + chance(r.upper) : `${chance(r.lower)}–${chance(r.upper)}`) +
    cell("Textbook formula", chance(r.simple)) + cell("Black–Scholes", chance(r.full)) +
    cell(coin(), usd(r.spot)) + cell("Distance to target", (100 * (b.level / r.spot - 1)).toFixed(1) + "%");
  const v2 = $("roV"); v2.className = "verdict " + v.cls; v2.innerHTML = `<i></i>${v.text}`;
  $("roOut").innerHTML = `<span class="badge">${pct(share, 0)} of this bet’s hours outside the models</span>`;
}

// ---------- patterns ----------
function longshots() {
  const L = INS[state.month].longshots.filter(r => r.bet_hours >= 40);
  const rows = L.map(r => ({ ...r, label: `${r.lo}–${r.hi}¢`, ratio: r.market / r.models, ratioLabel: (r.market / r.models).toFixed(1) + "×" }));
  const cheap = rows.filter(r => r.hi <= 5);
  const ratio = cheap.reduce((a, r) => a + r.market * r.bet_hours, 0) / cheap.reduce((a, r) => a + r.models * r.bet_hours, 0);
  $("lsTake").textContent = `Bets under 5¢ cost ${ratio.toFixed(1)}× what the models say they are worth`;
  draw("longshots", {
    height: 250, data: { values: rows },
    encoding: { x: { field: "label", type: "ordinal", sort: null, title: "Bet price", axis: { labelAngle: 0, labelOverlap: true } } },
    layer: [
      { mark: { type: "bar", cornerRadiusTopLeft: 4, cornerRadiusTopRight: 4, width: { band: 0.62 } },
        encoding: { y: { field: "ratio", type: "quantitative", title: "Crowd price ÷ model value", scale: { domain: [0, Math.max(2.2, ...rows.map(r => r.ratio)) * 1.1] }, axis: { labelExpr: "datum.value + '×'", tickCount: 5 } },
                    color: { condition: { test: "datum.ratio > 1.15", value: T.crowd }, value: T.opt },
                    tooltip: [{ field: "label", title: "Price level" }, { field: "market", title: "Crowd, avg %", format: ".2f" }, { field: "models", title: "Models, avg %", format: ".2f" },
                              { field: "textbook", title: "Textbook, avg %", format: ".2f" }, { field: "bet_hours", title: "Bet-hours", format: "," }] } },
      { mark: { type: "rule", strokeDash: [4, 3], color: T.muted }, encoding: { y: { datum: 1 } } },
      { mark: { type: "text", dy: -8, fontWeight: 600 }, encoding: { y: { field: "ratio", type: "quantitative" }, text: { field: "ratioLabel" } } },
    ],
  });
  const th = rows.map(r => [{ label: r.label, side: "Too high", s: r.too_high }, { label: r.label, side: "Too low", s: -r.too_low }]).flat();
  draw("tooHigh", {
    height: 250, data: { values: th },
    mark: { type: "bar", width: { band: 0.62 }, cornerRadius: 3 },
    encoding: {
      x: { field: "label", type: "ordinal", sort: null, title: "Bet price", axis: { labelAngle: 0, labelOverlap: true } },
      y: { field: "s", type: "quantitative", title: "← too low · too high →", scale: { domain: [Math.min(...th.map(r => r.s)) * 1.25, Math.max(...th.map(r => r.s)) * 1.12], nice: false }, axis: { labelExpr: "format(abs(datum.value), '.0%')", tickCount: 6 } },
      color: { field: "side", type: "nominal", scale: { domain: ["Too high", "Too low"], range: [T.crowd, T.opt] } },
      tooltip: [{ field: "label", title: "Price level" }, { field: "side", title: "Side" }, { field: "s", title: "Share of bet-hours", format: ".1%" }],
    },
  });
}

function heatmap() {
  const G = INS[state.month].groups.map(g => ({ ...g, Kind: g.kind === "reach" ? "Reach" : "Dip", Length: WINDOWS[g.window], txt: pct(g.outside_models, 0) }));
  const top = G.slice().sort((a, b) => b.outside_models - a.outside_models)[0];
  $("hmTake").textContent = `${{ day: "Daily", week: "Weekly", month: "Monthly", deadline: "Long-dated" }[top.window]} ${top.Kind.toLowerCase()} bets drift most: ${pct(top.outside_models, 0)} of hours outside the models`;
  draw("heatmap", {
    height: 200, data: { values: G },
    encoding: {
      x: { field: "Length", type: "ordinal", sort: Object.values(WINDOWS), title: null, axis: { labelAngle: 0, orient: "top", labelColor: T.text, labelFontSize: 12.5 } },
      y: { field: "Kind", type: "ordinal", sort: ["Reach", "Dip"], title: null, axis: { labelColor: T.text, labelFontSize: 12.5 } },
    },
    layer: [
      { mark: { type: "rect", cornerRadius: 6, stroke: T.panel, strokeWidth: 5 },
        encoding: { color: { field: "outside_models", type: "quantitative", scale: { range: [T.panel2, T.crowd], domain: [0, Math.max(...G.map(g => g.outside_models))] } },
                    tooltip: [{ field: "Kind" }, { field: "Length" }, { field: "txt", title: "Outside models" }, { field: "bets", title: "Bets" },
                              { field: "bet_hours", title: "Bet-hours", format: "," }, { field: "too_high_share", title: "Of those, too high", format: ".0%" },
                              { field: "band_width", title: "Model band width (pts)" }, { field: "limit_width", title: "Limit width (pts)" }] } },
      { mark: { type: "text", fontWeight: 600, fontSize: 15 },
        encoding: { text: { field: "txt" }, color: { condition: { test: `datum.outside_models > ${0.55 * Math.max(...G.map(g => g.outside_models))}`, value: "#ffffff" }, value: T.text } } },
    ],
  });
}

function hist() {
  const H = INS[state.month].gap_histogram.map(b => ({ ...b, mid: (b.lo + b.hi) / 2, side: b.hi <= -1 ? "Below" : b.lo >= 1 ? "Above" : "Near" }));
  const total = H.reduce((a, b) => a + b.n, 0);
  H.forEach(b => (b.share = b.n / total));
  draw("hist", {
    height: 220, data: { values: H },
    mark: { type: "rect", cornerRadiusTopLeft: 3, cornerRadiusTopRight: 3 },
    encoding: {
      x: { field: "lo", type: "quantitative", title: "Crowd minus models (points)", scale: { domain: [-12, 12] }, axis: { labelExpr: "datum.value > 0 ? '+' + datum.value : datum.value", tickCount: 8 } },
      x2: { field: "hi" },
      y: { field: "share", type: "quantitative", title: null, axis: { format: ".0%", tickCount: 4 } }, y2: { datum: 0 },
      color: { field: "side", type: "nominal", scale: { domain: ["Above", "Near", "Below"], range: [T.crowd, T.ref, T.opt] } },
      tooltip: [{ field: "lo", title: "From (pts)" }, { field: "hi", title: "To (pts)" }, { field: "share", title: "Share of bet-hours", format: ".1%" }],
    },
  });
}

function daily() {
  const D = INS[state.month].daily.map(d => ({ ...d, t: Date.parse(d.date + "T12:00:00Z") }));
  const st = D.flatMap(d => [{ t: d.t, date: d.date, side: "Too high", s: d.too_high }, { t: d.t, date: d.date, side: "Too low", s: d.too_low }]);
  const worst = D.slice().sort((a, b) => b.outside_models - a.outside_models)[0];
  $("dailyTake").textContent = `Mispricing comes in waves: the worst day, ${day(worst.t)}, had ${pct(worst.outside_models, 0)} of hours outside the models`;
  const x = { field: "t", type: "temporal", title: null, scale: { type: "utc", domain: [D[0].t - 43200e3, D[D.length - 1].t + 43200e3] },
              axis: { labelExpr: `utcFormat(datum.value, '${D.length > 45 ? "%b" : "%d %b"}')`, grid: false, tickCount: 8, labelAngle: 0, labelFlush: false } };
  draw("daily", {
    height: 150, data: { values: st },
    mark: { type: "bar", width: { band: 0.8 } },
    encoding: { x: { ...x, timeUnit: "utcyearmonthdate", axis: { ...x.axis } }, y: { field: "s", type: "quantitative", stack: true, title: null, axis: { format: ".0%", tickCount: 4 } },
                color: { field: "side", type: "nominal", scale: { domain: ["Too high", "Too low"], range: [T.crowd, T.opt] } },
                tooltip: [{ field: "date", title: "Day" }, { field: "side" }, { field: "s", title: "Share of bet-hours", format: ".1%" }] },
  });
  draw("dailyBtc", {
    height: 100, data: { values: D },
    encoding: { x: { ...x, timeUnit: "utcyearmonthdate" } },
    layer: [
      { mark: { type: "rule", color: T.opt, strokeWidth: 3, opacity: 0.45 }, encoding: { y: { field: "btc_low", type: "quantitative", scale: { zero: false }, title: null, axis: { format: "$,.0f", tickCount: 3 } }, y2: { field: "btc_high" } } },
      { mark: { type: "line", color: T.opt, strokeWidth: 1.6, point: D.length > 45 ? false : { size: 18, filled: true } },
        encoding: { y: { field: "btc", type: "quantitative" }, tooltip: [{ field: "date", title: "Day" }, { field: "btc", title: "Close", format: "$,.0f" }, { field: "btc_low", title: "Low", format: "$,.0f" }, { field: "btc_high", title: "High", format: "$,.0f" }, { field: "vol", title: "Option volatility %" }] } },
    ],
  });
}

function calibration() {
  const L = INS[state.month].longshots.filter(r => r.resolved_bets >= 5 && r.happened != null).map(r => ({ ...r, h: 100 * r.happened, label: `${r.lo}–${r.hi}¢` }));
  draw("calibration", {
    height: 220,
    layer: [
      { data: { values: [{ a: 0 }, { a: 100 }] }, mark: { type: "line", strokeDash: [4, 4], color: T.ref }, encoding: { x: { field: "a", type: "quantitative" }, y: { field: "a", type: "quantitative" } } },
      { data: { values: L }, mark: { type: "circle", color: T.crowd, opacity: 0.9, stroke: T.panel, strokeWidth: 1.5 },
        encoding: { x: { field: "first_price", type: "quantitative", title: "Crowd’s price (chance %)", scale: { domain: [0, 100] } },
                    y: { field: "h", type: "quantitative", title: "How often it happened (%)", scale: { domain: [0, 100] } },
                    size: { field: "resolved_bets", type: "quantitative", scale: { range: [40, 500] } },
                    tooltip: [{ field: "label", title: "Price level" }, { field: "first_price", title: "Crowd avg %", format: ".1f" }, { field: "h", title: "Happened %", format: ".1f" }, { field: "resolved_bets", title: "Settled bets" }] } },
    ],
  });
  const r = INS[state.month].resolved;
  $("calTake").textContent = `Did the crowd’s chances come true? ${r.happened} of ${r.bets.toLocaleString("en-US")} settled bets happened`;
}

function drivers() {
  const names = { "log days left": "More time left (per ×2.7 days)", "distance (sd)": "Target further away (per 1 sd)", weekend: "Weekend", "log orders": "More trading (per ×2.7 orders)" };
  const rows = Object.entries(names).map(([k, label]) => { const [e, lo, hi] = iv("regression | " + k); return { label, e, lo, hi, sig: lo > 0 || hi < 0 }; });
  draw("drivers", {
    height: 210, data: { values: rows }, encoding: { y: { field: "label", type: "nominal", sort: null, title: null, axis: { labelColor: T.text, labelLimit: 230 } } },
    layer: [
      { mark: { type: "rule", color: T.muted, strokeDash: [3, 3] }, encoding: { x: { datum: 0 } } },
      { mark: { type: "rule", strokeWidth: 2.5 }, encoding: { x: { field: "lo", type: "quantitative", title: "Change (points)" }, x2: { field: "hi" }, color: { condition: { test: "datum.sig", value: T.opt }, value: T.ref } } },
      { mark: { type: "point", filled: true, size: 110 }, encoding: { x: { field: "e", type: "quantitative" }, color: { condition: { test: "datum.sig", value: T.opt }, value: T.ref },
        tooltip: [{ field: "label", title: "Factor" }, { field: "e", title: "Effect (pts)", format: "+.2f" }, { field: "lo", title: "95% low", format: "+.2f" }, { field: "hi", title: "95% high", format: "+.2f" }] } },
    ],
  });
}

// ---------- money ----------
function trading() {
  const rules = [["outside realistic models", "Trade when outside the models"], ["outside model-free limits", "Trade when outside the limits"], ["off simple formula", "Trade when off the textbook"]];
  const rows = rules.map(([k, label]) => {
    const [e, lo, hi] = iv(`trading: ${k} | profit per trade (cents per $1 bet)`), w = iv(`trading: ${k} | share of trades that paid out`);
    const n = INS[state.month].trades[k];
    return { k, label: `${label} (${n.toLocaleString("en-US")})`, rule: label, n, e, lo, hi, win: w[0], txt: (e > 0 ? "+" : "") + e.toFixed(1) + "¢" };
  });
  const win = rows.find(r => r.lo > 0 && r.n >= 30);          // a handful of trades proves nothing
  $("tradeTake").textContent = win
    ? `“${win.rule}” looks profitable here` + (S.all.intervals[`trading: ${win.k} | profit per trade (cents per $1 bet)`][1] <= 0 ? ", but over all months its interval includes zero"
      : ". It survives a correction for testing six rules (adjusted p = 0.048), but only just, so treat it as a lead")
    : "No trading rule earns a profit you can tell apart from zero";
  draw("trading", {
    height: 200, data: { values: rows }, encoding: { y: { field: "label", type: "nominal", sort: null, title: null, axis: { labelColor: T.text, labelLimit: 240, labelFontSize: 12.5 } } },
    layer: [
      { mark: { type: "rule", color: T.muted, strokeDash: [3, 3] }, encoding: { x: { datum: 0 } } },
      { mark: { type: "rule", strokeWidth: 3, color: T.opt, opacity: 0.6 }, encoding: { x: { field: "lo", type: "quantitative", title: "Profit per $1 bet (cents)" }, x2: { field: "hi" } } },
      { mark: { type: "point", filled: true, size: 160, color: T.crowd },
        encoding: { x: { field: "e", type: "quantitative" }, tooltip: [{ field: "rule", title: "Rule" }, { field: "n", title: "Trades", format: "," }, { field: "txt", title: "Average profit" }, { field: "lo", title: "95% low", format: "+.1f" }, { field: "hi", title: "95% high", format: "+.1f" }, { field: "win", title: "Trades that paid out", format: ".0%" }] } },
      { mark: { type: "text", dy: -14, fontWeight: 600 }, encoding: { x: { field: "e", type: "quantitative" }, text: { field: "txt" } } },
    ],
  });
}

function brier() {
  const names = [["Brier market", "Crowd"], ["Brier simple formula", "Textbook"], ["Brier Black-Scholes", "Black–Scholes"], ["Brier local volatility", "Local vol"], ["Brier Heston", "Heston"], ["Brier Bates", "Bates"]];
  const rows = names.map(([k, label]) => { const [e, lo, hi] = iv("brier | " + k); return { label, e, lo, hi, crowd: label === "Crowd" }; });
  draw("brier", {
    height: 230, data: { values: rows }, encoding: { y: { field: "label", type: "nominal", sort: null, title: null, axis: { labelColor: T.text } } },
    layer: [
      { mark: { type: "rule", strokeWidth: 2.5, color: T.ref }, encoding: { x: { field: "lo", type: "quantitative", title: "Brier score (lower is better)", scale: { zero: false } }, x2: { field: "hi" } } },
      { mark: { type: "point", filled: true, size: 110 }, encoding: { x: { field: "e", type: "quantitative" }, color: { condition: { test: "datum.crowd", value: T.crowd }, value: T.opt },
        tooltip: [{ field: "label", title: "Forecaster" }, { field: "e", title: "Brier", format: ".4f" }, { field: "lo", title: "95% low", format: ".4f" }, { field: "hi", title: "95% high", format: ".4f" }] } },
    ],
  });
}

function fit() {
  const F = INS[state.month].model_fit.map(f => ({ ...f, txt: `${f.median.toFixed(2)} typical, ${f.p90.toFixed(2)} on bad hours` }));
  draw("fit", {
    height: 150, data: { values: F }, encoding: { y: { field: "model", type: "nominal", sort: null, title: null, axis: { labelColor: T.text, labelFontSize: 12.5 } } },
    layer: [
      { mark: { type: "bar", cornerRadiusEnd: 4, height: 20, color: T.opt },
        encoding: { x: { field: "median", type: "quantitative", title: "Typical miss (volatility points)", scale: { domain: [0, 4.2] }, axis: { tickCount: 6 } },
                    tooltip: [{ field: "model" }, { field: "median", title: "Median hour" }, { field: "p90", title: "Worst 10% of hours" }] } },
      { mark: { type: "tick", thickness: 2.5, size: 24, color: T.text }, encoding: { x: { field: "p90", type: "quantitative" } } },
      { mark: { type: "text", align: "left", dx: 10, fontWeight: 500, color: T.muted }, encoding: { x: { field: "p90", type: "quantitative" }, text: { field: "txt" } } },
    ],
  });
}

function sanity() {
  const s = INS[state.month].models_inside_limits;
  $("sanityTake").textContent = `The models land inside the limits ${pct(s)} of the time`;
  draw("sanity", {
    height: 70, data: { values: [{ k: "Inside", v: s }, { k: "Outside", v: 1 - s }] },
    mark: { type: "bar", height: 26 },
    encoding: { x: { field: "v", type: "quantitative", stack: true, title: null, axis: { format: "%", tickCount: 5 } },
                color: { field: "k", type: "nominal", scale: { domain: ["Inside", "Outside"], range: [T.opt, T.crowd] } },
                tooltip: [{ field: "k" }, { field: "v", title: "Share", format: ".1%" }] },
  });
}

// ---------- calculator ----------
const erf = x => { const s = Math.sign(x); x = Math.abs(x); const t = 1 / (1 + 0.3275911 * x);
  return s * (1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x)); };
const Phi = x => 0.5 * (1 + erf(x / Math.SQRT2));
function bsCall(S0, K, T, s) { const v = s * Math.sqrt(T), d1 = Math.log(S0 / K) / v + v / 2; return S0 * Phi(d1) - K * Phi(d1 - v); }
function bsPut(S0, K, T, s) { return bsCall(S0, K, T, s) - S0 + K; }
function touchReflection(S0, B, T, s) { return 2 * Phi(-Math.abs(Math.log(B / S0)) / (s * Math.sqrt(T))); }
function touchBS(S0, B, T, s) {
  const v = s * Math.sqrt(T), b = Math.log(B / S0), mu = -0.5 * s * s; if (b === 0) return 1;
  const side = b > 0 ? 1 : -1;
  return Phi(side * (-b + mu * T) / v) + Math.exp((2 * mu * b) / (s * s)) * Phi(side * (-b - mu * T) / v);
}
function limits(S0, B, T, sig, smile) {
  const vol = K => sig * (1 + 2 * smile * Math.abs(Math.log(K / S0)));
  const C = K => bsCall(S0, K, T, vol(K)), P = K => bsPut(S0, K, T, vol(K));
  const ks = []; for (let i = 0; i <= 1400; i++) ks.push(S0 * Math.exp(-1.6 + (3.2 * i) / 1400));
  const h = 1e-4 * B, above = Math.min(1, Math.max(0, (C(B - h) - C(B + h)) / (2 * h)));
  let up = { v: 1, K: null }, lo = { v: B > S0 ? above : 1 - above, y: null }, best = 0;
  for (const K of ks) {
    if (B > S0 && K < B) { const c = C(K) / (B - K); if (c < up.v) up = { v: c, K }; const e = (C(B) - P(K)) / (B - K); if (e > best) { best = e; lo.y = K; } }
    if (B < S0 && K > B) { const c = P(K) / (K - B); if (c < up.v) up = { v: c, K }; const e = (P(B) - C(K)) / (K - B); if (e > best) { best = e; lo.y = K; } }
  }
  lo.v = Math.min(up.v, lo.v + best);
  return { up, lo };
}
function calc() {
  const kind = state.calcKind, S0 = +$("cSpot").value, days = +$("cDays").value, sig = +$("cVol").value / 100, smile = +$("cSmile").value / 100;
  let B = +$("cLevel").value; const p = +$("cPrice").value, stake = +$("cStake").value, T = days / 365;
  $("cSpotV").textContent = usd(S0); $("cLevelV").textContent = usd(B); $("cDaysV").textContent = days + (days === 1 ? " day" : " days");
  $("cVolV").textContent = Math.round(sig * 100) + "%"; $("cSmileV").textContent = smile === 0 ? "none" : smile < 0.35 ? "mild" : smile < 0.7 ? "strong" : "very strong";
  $("cPriceV").textContent = p + "¢ (" + p + "% chance)"; $("cStakeV").textContent = usd(stake);
  const wrongSide = kind === "reach" ? B <= S0 : B >= S0;
  if (wrongSide) {
    $("cHead").textContent = kind === "reach" ? "Bitcoin is already above this target, so the bet has paid. Move the target above today’s price." : "Bitcoin is already below this target, so the bet has paid. Move the target below today’s price.";
    ["cResults", "cPayoff", "cRecipe"].forEach(id => ($(id).innerHTML = "")); ruler($("cRuler"), { max: 100, crowd: p, rebuild: true }); return;
  }
  const refl = 100 * Math.min(1, touchReflection(S0, B, T, sig)), bs = 100 * touchBS(S0, B, T, sig);
  const { up, lo } = limits(S0, B, T, sig, smile), U = 100 * up.v, Lw = 100 * lo.v;
  const move = (100 * (B / S0 - 1)).toFixed(1);
  let head;
  if (p > U) head = `At ${p}¢ the bet costs more than its hedge (${U.toFixed(1)}¢). Sell the bet, buy the hedge: about ${(p - U).toFixed(1)}¢ per $1, before costs.`;
  else if (p < Lw) head = `At ${p}¢ the bet is cheaper than options allow (${Lw.toFixed(1)}¢). Buy the bet, sell the hedge: about ${(Lw - p).toFixed(1)}¢ per $1, before costs.`;
  else head = `At ${p}¢ the price is inside what options allow (${Lw.toFixed(1)}–${U.toFixed(1)}¢). Black–Scholes says ${bs.toFixed(1)}%, so it ${Math.abs(p - bs) < 1 ? "looks fair" : p > bs ? `looks ${(p - bs).toFixed(1)} points high` : `looks ${(bs - p).toFixed(1)} points low`}, but only if you trust that model.`;
  $("cHead").textContent = head;
  ruler($("cRuler"), { max: 100, crowd: p, crowdLabel: `Market ${p}%`, limits: [Lw, U], models: [bs - 0.4, bs + 0.4], marks: [{ v: refl, label: "Textbook" }] });
  $("cResults").innerHTML = [
    ["Needs a move of", (move > 0 ? "+" : "") + move + "%"], ["Textbook formula", refl.toFixed(1) + "%"], ["Black–Scholes", bs.toFixed(1) + "%"],
    ["Lowest fair price", Lw.toFixed(1) + "¢"], ["Highest fair price", U.toFixed(1) + "¢"], ["Market price", p + "¢"],
  ].map(([k, v]) => `<div><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
  const shares = stake / (p / 100), win = shares - stake, ev = shares * (bs / 100) - stake;
  $("cPayoff").innerHTML = `<p><b>Your ${usd(stake)} at ${p}¢</b> buys ${shares.toFixed(1)} shares that each pay $1.</p>
    <p>If Bitcoin ${kind === "reach" ? "reaches" : "dips to"} ${usd(B)}: you get <b>${usd(shares)}</b>, a profit of <span class="crowd-c">${usd(win)}</span>. If not, you lose ${usd(stake)}.</p>
    <p>You break even only if the real chance is above <b>${p}%</b>. At the Black–Scholes chance of ${bs.toFixed(1)}%, your expected result is <b>${ev >= 0 ? "+" : "−"}${usd(Math.abs(ev))}</b>.</p>`;
  $("cRecipe").textContent = up.K ? `How the highest fair price is built: for each $1 bet, buy ${kind === "reach" ? "call" : "put"} options on 1/${Math.round(Math.abs(B - up.K)).toLocaleString("en-US")} of a Bitcoin with strike ${usd(up.K)}. If Bitcoin touches ${usd(B)}, ${kind === "reach" ? "sell" : "buy"} that much Bitcoin for delivery at expiry. You always end with at least $1, for ${U.toFixed(1)}¢.` : "";
  const curve = []; for (let i = 0; i <= 120; i++) { const L = S0 * Math.exp(-0.9 + (1.8 * i) / 120); if (Math.abs(L - S0) < 1) continue; curve.push({ L, c: 100 * touchBS(S0, L, T, sig), side: L > S0 ? "reach" : "dip" }); }
  draw("cCurve", {
    height: 190,
    layer: [
      { data: { values: curve }, mark: { type: "line", color: T.opt, strokeWidth: 2 }, encoding: { x: { field: "L", type: "quantitative", title: "Target price", axis: { format: "$,.0s", tickCount: 4, labelOverlap: true }, scale: { type: "log", domain: [S0 * 0.4, S0 * 2.5] } }, y: { field: "c", type: "quantitative", title: null, axis: { labelExpr: "datum.value + '%'" }, scale: { domain: [0, 100] } }, detail: { field: "side" } } },
      { data: { values: [{ L: S0 }] }, mark: { type: "rule", strokeDash: [3, 3], color: T.muted }, encoding: { x: { field: "L", type: "quantitative" } } },
      { data: { values: [{ L: B, c: bs }] }, mark: { type: "point", filled: true, size: 140, color: T.crowd, stroke: T.panel, strokeWidth: 2 }, encoding: { x: { field: "L", type: "quantitative" }, y: { field: "c", type: "quantitative" }, tooltip: [{ field: "L", title: "Target", format: "$,.0f" }, { field: "c", title: "Chance %", format: ".1f" }] } },
    ],
  });
}

// ---------- wiring: one screen at a time ----------
const VIEWS = {
  overview: () => { stats(); ladder(); direction(); months(); },
  explore: async () => { fillWindows(); fillBets(state.betMonth === state.month); state.betMonth = state.month; await chips(); await drawBet(); },
  patterns: () => { longshots(); heatmap(); hist(); daily(); calibration(); drivers(); },
  profit: () => { trading(); brier(); fit(); sanity(); },
  calc: () => calc(),
  method: () => {},
};
let current = "overview";
const painted = {};
function paint() {
  const key = state.coin + "|" + state.month + "|" + document.documentElement.dataset.theme;
  if (painted[current] === key) return;
  painted[current] = key;
  return VIEWS[current]();
}
// A single bet belongs to one month, so the explorer shows March until a month is picked.
function useMonth() {
  const pooled = POOLS.includes(state.pick);
  state.month = current === "explore" && pooled ? DESIGN : state.pick;
  $("monthPick").value = state.month;
  $("monthPick").querySelectorAll("option").forEach(o => (o.disabled = current === "explore" && POOLS.includes(o.value)));
}
function setMonth(m) { state.pick = m; show(current, true); }
function fillMonths() {
  const ms = monthList();
  if (!designed() && state.pick === "holdout") state.pick = "all";       // every Ethereum month is held out
  $("monthPick").innerHTML = `<option value="all">All ${ms.length} months together</option>` +
    (designed() ? `<option value="holdout">The ${ms.length - 1} holdout months</option>` : "") + `<optgroup label="One month">` +
    ms.map(m => `<option value="${m}">${monthName(m)}${m === DESIGN && designed() ? " (design)" : ""}</option>`).join("") + "</optgroup>";
}
async function setCoin(c) {
  await loadCoin(c);
  $("coinPick").value = c;
  fillMonths(); facts();
  show(current, true);
}
function show(view, stay) {
  if (!VIEWS[view]) view = "overview";
  current = view;
  useMonth();
  document.querySelectorAll(".view").forEach(v => (v.hidden = v.dataset.view !== view));
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("on", a.dataset.view === view));
  const sec = document.querySelector(`.view[data-view="${view}"]`);
  const own = view === "method" || view === "calc";             // these two pages are about Bitcoin only
  $("pageTitle").textContent = own ? sec.dataset.title : sec.dataset.title.replace("Bitcoin", coin());
  $("pageSub").textContent = (own ? sec.dataset.sub : sec.dataset.sub.replace("Bitcoin", coin())) +
    (own ? "" : ` Showing ${coin()}, ${monthName(state.month)}${state.month === DESIGN && designed() ? ", the design month" : ""}.`);
  $("monthField").hidden = own;
  $("coinField").hidden = own;
  if (!stay) window.scrollTo({ top: 0 });
  if (S) paint();
}
const route = () => show((location.hash.match(/^#\/(\w+)/) || [])[1]);
window.addEventListener("hashchange", route);
function themeLabel() { $("themeLbl").textContent = document.documentElement.dataset.theme === "dark" ? "Light mode" : "Dark mode"; }

$("monthPick").addEventListener("change", e => setMonth(e.target.value));
$("coinPick").addEventListener("change", e => setCoin(e.target.value).catch(err => console.error(err)));
$("themeBtn").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next; localStorage.setItem("theme", next); themeLabel();
  T = theme(); hero(); paint();
});
$("kindPick").addEventListener("change", e => { state.kind = e.target.value; fillWindows(); fillBets(false); drawBet(); });
$("windowPick").addEventListener("change", e => { state.window = e.target.value; fillBets(false); drawBet(); });
$("betPick").addEventListener("change", e => { state.bet = e.target.value; drawBet(); });
$("chips").addEventListener("click", e => { const id = e.target.closest(".chip")?.dataset.id; if (id) selectBet(id); });
$("cKind").addEventListener("click", e => {
  const k = e.target.closest("button")?.dataset.k; if (!k) return; state.calcKind = k;
  document.querySelectorAll("#cKind button").forEach(b => b.setAttribute("aria-pressed", b.dataset.k === k));
  const S0 = +$("cSpot").value; $("cLevel").value = Math.round((k === "reach" ? S0 * 1.15 : S0 * 0.85) / 500) * 500; calc();
});
["cSpot", "cLevel", "cDays", "cVol", "cSmile", "cPrice", "cStake"].forEach(id => $(id).addEventListener("input", calc));

themeLabel();
route();
(async () => {
  await loadCoin("btc");
  fillMonths(); useMonth(); facts(); guide();
  await paint();
  await hero();
})().catch(err => { console.error(err); $("demo").innerHTML = `<p>Could not load the data (${err.message}). Reload the page to try again.</p>`; });

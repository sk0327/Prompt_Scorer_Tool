"use strict";
const $ = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* el("div", {class:"x", onclick:f}, child, "text") - text is always set as text, never as HTML */
function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "style") node.style.cssText = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat(Infinity).filter(k => k !== null && k !== undefined && k !== false));
  return node;
}

const CHECKS = {
  persona_use: ["Persona use", "--warn", "Age, budget and profile are stated correctly"],
  intent_trigger: ["Intent and trigger", "--iris", "The goal and the reason are both there"],
  repetition: ["Repetition", "--rose", "No stock openings or endings"],
  spread: ["Spread", "--sky", "Attribute values are not lopsided"],
  similarity: ["Similarity", "--lime", "No near-duplicate prompts"],
  length: ["Length", "--mute", "Word count fits the prompt type"],
  contradiction: ["Contradiction", "--bad", "Claims can all be true of one person"],
  human_likeness: ["Human-likeness", "--sky", "Reads like a real person wrote it"],
};
const FINDING = {missing_detail: "persona_use", wrong_detail: "persona_use", missing_intent: "intent_trigger", missing_trigger: "intent_trigger",
  repetition: "repetition", length: "length", similarity: "similarity", contradiction: "contradiction", human_likeness: "human_likeness", spread: "spread"};
const colour = check => `var(${CHECKS[FINDING[check] || check][1]})`;
const words = s => s.replace(/_/g, " ");
const pct = v => v === undefined || v === null ? "skipped" : Math.round(v * 100) + "%";

const VIEWS = {map: "Map", scorecard: "Scorecard", prompts: "Prompts", bench: "Test bench", similarity: "Similarity",
  model: "Model review", ratings: "Human ratings", domains: "Domains", tuning: "Tuning", guide: "How it works"};

const S = {split: "dev", domain: "all", auto: false, overrides: {}, upload: null, confirmed: false, replies: [],
  data: null, meta: null, view: "map", filter: {check: "", type: "", q: "", flagged: false},
  bench: {text: "", brief: ""}, batches: null, sample: null, stars: {}, raterFiles: [], ratingResult: null};

async function api(url, extra = {}) {
  const body = {split: S.split, auto: S.auto, overrides: S.overrides, replies: S.replies,
    upload: S.upload, confirm_holdout: S.confirmed, ...extra};
  let res;
  try { res = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); }
  catch (e) { throw new Error("Could not reach the server. Check that it is running."); }
  const out = await res.json().catch(() => ({error: `The server answered ${res.status}.`}));
  if (!res.ok) throw new Error(out.error || `The server answered ${res.status}.`);
  return out;
}
let toastTimer;
function toast(message) {
  const t = $("toast"); t.textContent = message; t.classList.add("on");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("on"), 4200);
}
const guard = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };
function download(name, text, type = "text/plain") {
  const a = el("a", {href: URL.createObjectURL(new Blob([text], {type})), download: name});
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
/* cells that start like a formula are quoted so spreadsheets do not run them */
const csv = rows => "\ufeff" + rows.map(r => r.map(v => {
  let s = String(v ?? ""); if (/^[=+\-@]/.test(s)) s = "'" + s;
  return `"${s.replace(/"/g, '""')}"`;
}).join(",")).join("\r\n");

const sets = () => S.data.sets.filter(s => S.domain === "all" || s.code === S.domain);
const rows = () => sets().flatMap(s => s.prompts.map(p => ({...p, set: s})));
function view() {
  const list = sets(), names = Object.keys(S.data.scores).filter(n => list.some(s => n in s.scores));
  const scores = Object.fromEntries(names.map(n => {
    const v = list.filter(s => n in s.scores).map(s => s.scores[n]); return [n, v.reduce((a, b) => a + b, 0) / v.length];
  }));
  const ev = list.map(s => s.evaluation).filter(Boolean), sum = f => ev.reduce((a, e) => a + f(e), 0);
  const vals = Object.values(scores);
  return {scores, quality: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null,
    prompts: rows().length, flagged: rows().filter(p => p.findings.length).length, labelled: ev.length > 0,
    planted: sum(e => e.planted), found: sum(e => e.found), clean: sum(e => e.clean), wrong: sum(e => e.clean_wrongly_flagged.length)};
}
function count(node, to, suffix = "") {
  if (reduced) { node.textContent = Math.round(to) + suffix; return; }
  const t0 = performance.now();
  const step = t => { const k = Math.min(1, (t - t0) / 1100); node.textContent = Math.round(to * (1 - (1 - k) ** 3)) + suffix; if (k < 1) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}
function meter(value, colourName) {
  const i = el("i");
  requestAnimationFrame(() => requestAnimationFrame(() => i.style.width = (value || 0) * 100 + "%"));
  return el("div", {class: "meter", style: `--c:${colourName}`}, i);
}
const empty = (title, text) => el("div", {class: "panel"}, el("h2", {}, title), el("p", {class: "mute"}, text));
const heading = (title, text) => el("div", {}, el("h1", {}, title), el("p", {class: "mute"}, text));

const ID = /[\w]+-(?:dev|spread|holdout)-\d+/g;
/* prompt IDs inside a message become buttons */
function linked(message, open) {
  const ids = message.match(ID) || [];
  return message.split(ID).flatMap((part, i) => [part, ids[i] ? el("button", {class: "idlink", onclick: e => { e.stopPropagation(); open(ids[i]); }}, ids[i]) : null]);
}

/* ---------- drawer ---------- */
function openPrompt(code, id) {
  const set = S.data.sets.find(s => s.code === code), p = set && set.prompts.find(q => q.id === id);
  if (!p) return;
  const d = $("drawer");
  d.replaceChildren(
    el("div", {class: "row"}, el("h3", {}, p.id), el("span", {class: "tag"}, set.subject), el("span", {class: "tag"}, p.category), el("span", {class: "grow"}), el("button", {onclick: closeDrawer}, "Close")),
    el("blockquote", {}, p.text),
    el("dl", {class: "facts"}, [["Persona", p.persona], ...Object.entries(p.details).map(([k, v]) => [words(k), v]), ["intent", p.intent], ["trigger", p.trigger], ["words", p.words], ...(p.rating ? [["model's human-likeness", p.rating + " / 5"]] : [])]
      .map(([k, v]) => [el("dt", {}, k), el("dd", {}, String(v))])),
    el("h2", {style: "margin-top:22px"}, p.findings.length ? "Problems found" : "No problems found"),
    ...p.findings.map(f => el("div", {class: "finding", style: `--c:${colour(f.check)}`}, el("b", {}, words(f.check)), el("div", {}, linked(f.message, id => openPrompt(code, id))),
      (f.message.match(ID) || []).map(other => { const q = set.prompts.find(x => x.id === other); return q ? el("p", {class: "mute"}, `${other}: ${q.text}`) : null; }))),
    set.labelled ? el("p", {class: "mute"}, "Planted fault in test data: " + (p.planted.map(words).join(", ") || "none")) : null,
    S.split !== "holdout" ? el("button", {class: "primary", onclick: () => { S.bench = {text: p.text, from: p.text, brief: [...Object.entries(p.details).map(([k, v]) => `${words(k).replace("monthly ", "")} ${v}`), p.intent && "wants " + p.intent, p.trigger && "because " + p.trigger].filter(Boolean).join(", ")}; closeDrawer(); if (location.hash === "#bench") render(); else location.hash = "bench"; }}, "Edit in test bench") : null);
  d.classList.add("on"); $("scrim").classList.add("on"); d.querySelector("button").focus();
}
function closeDrawer() { $("drawer").classList.remove("on"); $("scrim").classList.remove("on"); }

/* Contour lines around points (marching squares over a smooth density field). */
function contours(points, W, H, spread, levels) {
  const step = 6, nx = Math.ceil(W / step) + 1, ny = Math.ceil(H / step) + 1, field = new Float32Array(nx * ny), reach = Math.ceil(spread * 3 / step);
  for (const p of points) {
    const gx = Math.round(p.x / step), gy = Math.round(p.y / step);
    for (let y = Math.max(0, gy - reach); y <= Math.min(ny - 1, gy + reach); y++)
      for (let x = Math.max(0, gx - reach); x <= Math.min(nx - 1, gx + reach); x++)
        field[y * nx + x] += Math.exp(-((x * step - p.x) ** 2 + (y * step - p.y) ** 2) / (2 * spread * spread));
  }
  return levels.map(level => {
    const path = new Path2D();
    for (let y = 0; y < ny - 1; y++) for (let x = 0; x < nx - 1; x++) {
      const v = [field[y * nx + x], field[y * nx + x + 1], field[(y + 1) * nx + x + 1], field[(y + 1) * nx + x]];
      const corner = [[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1]], cut = [];
      for (let e = 0; e < 4; e++) {
        const a = v[e], b = v[(e + 1) % 4];
        if ((a > level) === (b > level)) continue;
        const t = (level - a) / (b - a), from = corner[e], to = corner[(e + 1) % 4];
        cut.push([(from[0] + (to[0] - from[0]) * t) * step, (from[1] + (to[1] - from[1]) * t) * step]);
      }
      for (let i = 0; i + 1 < cut.length; i += 2) { path.moveTo(...cut[i]); path.lineTo(...cut[i + 1]); }
    }
    return path;
  });
}

/* ---------- map: every prompt is a dot ---------- */
let sky = null;
function mapView() {
  const t = view(), canvas = el("canvas", {"aria-label": "Map of prompts grouped by domain. The same data is listed under Prompts.", role: "img"});
  const picked = {check: ""};
  const big = el("span", {}, "0");
  const facts = [["Prompts", t.prompts], ["Flagged", t.flagged],
    ...(t.labelled ? [["Planted faults caught", `${t.found} of ${t.planted}`], ["Clean prompts wrongly flagged", `${t.wrong} of ${t.clean}`]] : [])];
  const names = ["persona_use", "intent_trigger", "repetition", "similarity", ...["length", "contradiction", "human_likeness"].filter(n => n in t.scores)];
  const legend = el("div", {class: "legend"}, [["", "Clean", "--clean"], ...names.map(n => [n, CHECKS[n][0], CHECKS[n][1]])].map(([key, label, c]) =>
    el("button", {class: "chip", style: `--c:var(${c})`, "aria-pressed": "false", onclick: e => {
      const value = key || "clean"; picked.check = picked.check === value ? "" : value;
      legend.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", "false"));
      e.currentTarget.setAttribute("aria-pressed", String(picked.check === value)); if (sky) sky.refilter();
    }}, el("i"), label)));
  const notes = sets().flatMap(s => s.set_findings.map(f => `${s.subject}: ${f.message}`));
  const node = el("div", {class: "hero"},
    el("div", {class: "sky"}, canvas, legend),
    el("div", {class: "side"},
      el("h1", {}, "Every prompt, on one map."),
      el("p", {class: "mute"}, "Each dot is a prompt. Red contour lines mark where problems cluster. Hover to read, click to see why."),
      el("div", {class: "panel"}, el("div", {class: "score"}, big, el("small", {}, " / 100")), el("div", {class: "mute"}, "Quality score: average of all checks that ran")),
      el("div", {class: "panel"}, el("dl", {class: "facts"}, facts.map(([k, v]) => [el("dt", {}, k), el("dd", {}, String(v))]))),
      notes.length ? el("div", {class: "panel"}, el("b", {}, "Whole-set problems"), notes.slice(0, 3).map(n => el("div", {class: "finding", style: "--c:var(--sky)"}, n)), notes.length > 3 ? el("a", {href: "#scorecard", style: "color:var(--iris)"}, `See all ${notes.length} in the scorecard`) : null) : null));
  requestAnimationFrame(() => { count(big, (t.quality || 0) * 100); sky = makeSky(canvas, picked); });
  return node;
}
function makeSky(canvas, picked) {
  const ctx = canvas.getContext("2d"), groups = sets(), start = performance.now();
  let W = 0, H = 0, dots = [], hubs = [], hover = null, raf = 0, terrain = [], trouble = [], spread = 20;
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  function layout() {
    const r = canvas.getBoundingClientRect(), ratio = devicePixelRatio || 1;
    W = r.width; H = r.height; canvas.width = W * ratio; canvas.height = H * ratio; ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    const cols = Math.ceil(Math.sqrt(groups.length * W / Math.max(H, 1))) || 1, lines = Math.ceil(groups.length / cols);
    dots = []; hubs = [];
    groups.forEach((s, g) => {
      const row = Math.floor(g / cols), inRow = Math.min(cols, groups.length - row * cols);
      const cx = (g % cols + .5) * W / cols + (cols - inRow) * W / cols / 2, cy = (row + .5) * (H - 72) / lines;
      const radius = Math.min(W / cols, (H - 72) / lines) * .34;
      hubs.push({x: cx, y: cy + radius + 20, name: s.subject, score: Object.values(s.scores).reduce((a, b) => a + b, 0) / Object.values(s.scores).length});
      s.prompts.forEach((p, i) => {
        const a = i * 2.39996, d = radius * Math.sqrt((i + .5) / s.prompts.length);
        dots.push({p, code: s.code, cx, cy, x: cx + Math.cos(a) * d, y: cy + Math.sin(a) * d,
          r: Math.max(3, Math.min(7, radius / 18)) * (p.findings.length ? 1.2 : 1), seed: i * 1.7 + g, delay: g * 90 + i * 14});
      });
    });
    spread = Math.max(11, Math.min(W / cols, (H - 72) / lines) * .085);
    terrain = contours(dots, W, H, spread, [.12, .5, 1.1, 1.9, 2.8, 3.8]);
    markTrouble();
    draw();
  }
  function markTrouble() {
    const bad = picked.check === "clean" ? [] : dots.filter(d => d.p.findings.length && matches(d));
    trouble = contours(bad, W, H, spread, [.35, .8, 1.4]);
  }
  const matches = d => !picked.check || (picked.check === "clean" ? !d.p.findings.length : d.p.findings.some(f => FINDING[f.check] === picked.check));
  function frame(now) {
    ctx.clearRect(0, 0, W, H);
    const ink = css("--ink"), mute = css("--mute");
    const palette = Object.fromEntries(Object.entries(CHECKS).map(([k, v]) => [k, css(v[1])])), clean = css("--clean");
    const byId = {};
    dots.forEach(d => {
      const k = reduced ? 1 : Math.max(0, Math.min(1, (now - start - d.delay) / 800)), e = 1 - (1 - k) ** 3, drift = reduced ? 0 : 1.6;
      d.px = d.cx + (d.x - d.cx) * e + Math.sin(now / 1400 + d.seed) * drift;
      d.py = d.cy + (d.y - d.cy) * e + Math.cos(now / 1700 + d.seed) * drift;
      d.alpha = e; byId[d.code + d.p.id] = d;
    });
    const shown = i => reduced ? 1 : Math.max(0, Math.min(1, (now - start - i * 160) / 600));
    ctx.lineWidth = 1; ctx.strokeStyle = mute;
    terrain.forEach((path, i) => { ctx.globalAlpha = (i ? .22 : .38) * shown(i); ctx.stroke(path); });
    ctx.strokeStyle = css("--bad");
    trouble.forEach((path, i) => { ctx.globalAlpha = (.3 + i * .15) * shown(i + 4); ctx.stroke(path); });
    ctx.globalAlpha = 1;
    dots.forEach(d => d.p.findings.forEach(f => {           /* join near-duplicate pairs */
      const m = f.check === "similarity" && /too close to (\S+)/.exec(f.message), o = m && byId[d.code + m[1]];
      if (!o) return;
      ctx.globalAlpha = .55 * d.alpha * (matches(d) ? 1 : .15); ctx.strokeStyle = palette.similarity;
      ctx.beginPath(); ctx.moveTo(d.px, d.py); ctx.lineTo(o.px, o.py); ctx.stroke();
    }));
    dots.forEach(d => {
      const main = d.p.findings[0], c = main ? palette[FINDING[picked.check && picked.check !== "clean" && matches(d) ? picked.check : main.check]] : clean;
      const on = matches(d) ? 1 : .12;
      ctx.fillStyle = c; ctx.strokeStyle = c;
      if (main && !reduced) {
        const pulse = (now / 1900 + d.seed / 7) % 1;
        ctx.globalAlpha = (1 - pulse) * .5 * on * d.alpha; ctx.beginPath(); ctx.arc(d.px, d.py, d.r + pulse * 9, 0, 7); ctx.stroke();
      }
      ctx.globalAlpha = .16 * on * d.alpha; ctx.beginPath(); ctx.arc(d.px, d.py, d.r * 2.1, 0, 7); ctx.fill();
      ctx.globalAlpha = on * d.alpha; ctx.beginPath(); ctx.arc(d.px, d.py, d === hover ? d.r + 3 : d.r, 0, 7); ctx.fill();
      if (d === hover) { ctx.strokeStyle = ink; ctx.lineWidth = 2; ctx.stroke(); ctx.lineWidth = 1; }
    });
    ctx.globalAlpha = 1; ctx.textAlign = "center";
    ctx.lineJoin = "round"; ctx.strokeStyle = css("--panel"); ctx.lineWidth = 5;
    hubs.forEach(h => {
      ctx.font = "600 13px 'Instrument Sans',system-ui"; ctx.strokeText(h.name, h.x, h.y);
      ctx.font = "12px 'Instrument Sans',system-ui"; ctx.strokeText(pct(h.score), h.x, h.y + 15);
      ctx.fillStyle = ink; ctx.font = "600 13px 'Instrument Sans',system-ui"; ctx.fillText(h.name, h.x, h.y);
      ctx.fillStyle = mute; ctx.font = "12px 'Instrument Sans',system-ui"; ctx.fillText(pct(h.score), h.x, h.y + 15);
    });
  }
  function loop(now) { if (!canvas.isConnected) return; frame(now); if (!reduced) raf = requestAnimationFrame(loop); }
  function draw() { cancelAnimationFrame(raf); raf = requestAnimationFrame(loop); }
  canvas.addEventListener("mousemove", e => {
    const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    hover = dots.find(d => Math.hypot(d.px - x, d.py - y) < d.r + 5) || null;
    const tip = $("tip");
    if (hover) {
      tip.replaceChildren(el("b", {}, hover.p.id), el("div", {}, hover.p.text), el("div", {class: "mute"}, [...new Set(hover.p.findings.map(f => words(f.check)))].join(", ") || "clean"));
      tip.style.left = Math.min(e.clientX + 14, innerWidth - 320) + "px"; tip.style.top = Math.min(e.clientY + 14, innerHeight - 130) + "px";
    }
    tip.classList.toggle("on", !!hover); if (reduced) draw();
  });
  canvas.addEventListener("mouseleave", () => { hover = null; $("tip").classList.remove("on"); });
  canvas.addEventListener("click", e => {
    const r = canvas.getBoundingClientRect(), d = dots.find(d => Math.hypot(d.px - e.clientX + r.left, d.py - e.clientY + r.top) < d.r + 8);
    if (d) { $("tip").classList.remove("on"); openPrompt(d.code, d.p.id); }
  });
  new ResizeObserver(() => { if (canvas.isConnected) layout(); }).observe(canvas);
  layout();
  return {draw, refilter: () => { markTrouble(); draw(); }};
}

/* ---------- scorecard ---------- */
function goPrompts(check, code) {
  S.filter = {check, type: "", q: "", flagged: !!check}; if (code) S.domain = code; location.hash = "prompts"; syncBar(); render();
}
function scorecardView() {
  const t = view(), list = sets();
  const checks = Object.keys(CHECKS).filter(n => n in t.scores);
  const skipped = [...new Set(list.flatMap(s => s.skipped.map(x => `${words(x.check)} skipped: ${x.reason}`)))];
  const modelOff = !S.replies.length;
  const bars = el("div", {class: "panel"}, el("h2", {}, "Check scores"), el("p", {class: "mute"}, "Share of prompts with no finding. Select a row to see those prompts."),
    checks.map(n => el("button", {class: "check", onclick: () => goPrompts(n === "spread" ? "" : n)}, el("span", {}, CHECKS[n][0], el("small", {}, CHECKS[n][2])), meter(t.scores[n], `var(${CHECKS[n][1]})`), el("b", {}, pct(t.scores[n])))),
    modelOff ? el("p", {class: "mute", style: "margin-top:12px"}, "Contradiction and human-likeness need a language model. Add its replies under Model review.") : null,
    skipped.map(x => el("p", {class: "mute"}, x)));
  const planted = t.labelled ? el("div", {class: "panel"}, el("h2", {}, "Against planted faults"),
    el("p", {class: "mute"}, "Test data contains deliberate mistakes. This is how many the checks caught."),
    el("div", {class: "row"}, el("div", {class: "score"}, `${t.found}`), el("span", {class: "mute"}, `of ${t.planted} caught`)),
    meter(t.planted ? t.found / t.planted : 0, "var(--clean)"),
    el("p", {style: "margin-top:12px"}, `${t.wrong} of ${t.clean} clean prompts were flagged anyway.`),
    list.flatMap(s => (s.evaluation ? [...s.evaluation.missed.map(m => ["missed", s.code, m.split(" ")[0], m]), ...s.evaluation.clean_wrongly_flagged.map(i => ["wrongly flagged", s.code, i, i])] : []))
      .map(([kind, code, id, label]) => el("button", {class: "chip", style: "--c:var(--bad)", onclick: () => openPrompt(code, id)}, el("i"), `${kind}: ${words(label)}`)))
    : empty("Against planted faults", "This set has no labels file, so there is nothing to compare with.");
  const cols = checks.filter(n => n !== "spread");
  const heat = el("div", {class: "panel scroll"}, el("h2", {}, "Where the problems are"), el("p", {class: "mute"}, "Prompts with a finding, by domain and check."),
    el("table", {class: "heat"}, el("thead", {}, el("tr", {}, el("th", {}, "Domain"), cols.map(n => el("th", {}, CHECKS[n][0])))),
      el("tbody", {}, list.map(s => el("tr", {}, el("th", {}, s.subject), cols.map(n => {
        const k = s.prompts.filter(p => p.findings.some(f => FINDING[f.check] === n)).length;
        return el("td", {}, el("button", {style: `--c:var(${CHECKS[n][1]});--a:${Math.round(k / s.prompts.length * 160)}%`, "aria-label": `${s.subject}, ${CHECKS[n][0]}: ${k}`, onclick: () => goPrompts(n, s.code)}, String(k)));
      }))))));
  const people = el("div", {class: "panel scroll"}, el("h2", {}, "By persona"), el("table", {}, el("thead", {}, el("tr", {}, ["Persona", "Domain", "Prompts", "Without problems"].map(h => el("th", {}, h)))),
    el("tbody", {}, list.flatMap(s => s.personas.map(pe => {
      const mine = s.prompts.filter(p => p.persona_id === pe.id); if (!mine.length) return null;
      const ok = mine.filter(p => !p.findings.length).length / mine.length;
      return el("tr", {}, el("td", {}, pe.description), el("td", {class: "mute"}, s.subject), el("td", {}, String(mine.length)), el("td", {style: "min-width:150px"}, pct(ok), meter(ok, "var(--clean)")));
    })))));
  const values = el("div", {class: "panel scroll"}, el("h2", {}, "Counts per value"), el("p", {class: "mute"}, "How often each attribute value is used."),
    el("table", {}, el("thead", {}, el("tr", {}, ["Domain", "Attribute", "Value: prompts"].map(h => el("th", {}, h)))),
      el("tbody", {}, list.flatMap(s => Object.entries(s.value_counts).map(([name, counts]) => el("tr", {}, el("td", {class: "mute"}, s.subject), el("td", {}, words(name)),
        el("td", {}, Object.entries(counts).map(([v, n]) => el("span", {class: "tag", style: n ? null : "--c:var(--warn)"}, `${v}: ${n}`)))))))));
  const whole = list.flatMap(s => s.set_findings.map(f => el("div", {class: "finding", style: `--c:${colour(f.check)}`}, el("b", {}, `${s.subject}: ${words(f.check)}`), el("div", {}, f.message))));
  const setPanel = el("div", {class: "panel"}, el("h2", {}, "Whole-set problems"), whole.length ? whole : el("p", {class: "mute"}, "None found."));
  return el("div", {class: "stack"}, el("div", {class: "row"}, heading("Scorecard", `${t.prompts} prompts, ${t.flagged} with at least one problem.`), el("span", {class: "grow"}),
    el("button", {onclick: () => download(`report_${S.split}.json`, JSON.stringify(S.data, null, 2), "application/json")}, "Download full report"),
    el("button", {onclick: () => print()}, "Print")), el("div", {class: "cols"}, bars, planted), heat, people, setPanel, values);
}

/* ---------- prompts ---------- */
const ALL_PROMPTS = () => ({check: "", type: "", q: "", flagged: false});
function filtered() {
  const f = S.filter, q = f.q.trim().toLowerCase(), all = rows();
  /* searching an ID also brings up the prompts it is linked to */
  const related = new Set(all.filter(p => p.id.toLowerCase() === q).flatMap(p => p.findings.flatMap(x => x.message.match(ID) || [])));
  return all.filter(p => (!f.flagged || p.findings.length) && (!f.check || p.findings.some(x => FINDING[x.check] === f.check))
    && (!f.type || p.category === f.type) && (!q || related.has(p.id) || `${p.id} ${p.text} ${p.persona}`.toLowerCase().includes(q)));
}
function promptsView() {
  const body = el("tbody"), total = el("span", {class: "mute"});
  const jump = id => {
    if (!body.querySelector(`[data-id="${id}"]`)) { S.filter = ALL_PROMPTS(); render(); }
    const row = document.querySelector(`main tr[data-id="${id}"]`);
    if (!row) return toast(id + " is not in the set on screen.");
    row.scrollIntoView({block: "center", behavior: reduced ? "auto" : "smooth"}); row.classList.remove("flash"); void row.offsetWidth; row.classList.add("flash"); row.focus({preventScroll: true});
  };
  const fill = () => {
    const list = filtered(), serial = new Map(rows().map((p, i) => [p.set.code + p.id, i + 1])); total.textContent = `${list.length} of ${rows().length} prompts`;
    let domain = "";
    body.replaceChildren(...list.flatMap(p => {
      const head = p.set.code !== domain ? el("tr", {class: "group"}, el("th", {colspan: "5"}, `${p.set.subject} (${p.set.prompts.length} prompts)`)) : null;
      domain = p.set.code;
      return [head, el("tr", {class: "click", tabindex: "0", "data-id": p.id, onclick: () => openPrompt(p.set.code, p.id), onkeydown: e => { if (e.key === "Enter" && e.target === e.currentTarget) openPrompt(p.set.code, p.id); }},
        el("td", {class: "mute"}, String(serial.get(p.set.code + p.id))), el("td", {style: "white-space:nowrap"}, p.id), el("td", {}, p.category), el("td", {}, p.text),
        el("td", {}, p.findings.length ? p.findings.map(f => el("div", {class: "why"}, el("span", {class: "tag", style: `--c:${colour(f.check)}`}, words(f.check)), el("small", {}, linked(f.message, jump)))) : el("span", {class: "tag", style: "--c:var(--clean)"}, "clean")))].filter(Boolean);
    }));
    if (!list.length) body.append(el("tr", {}, el("td", {colspan: "5", class: "mute"}, "No prompts match. Clear a filter to see more.")));
  };
  const pick = (key, label, options) => el("select", {"aria-label": label, onchange: e => { S.filter[key] = e.target.value; fill(); }},
    [["", label], ...options].map(([v, t]) => el("option", {value: v, selected: S.filter[key] === v}, t)));
  const exportRows = () => [["domain", "id", "type", "persona", "intent", "trigger", "prompt", "problems", "messages"],
    ...filtered().map(p => [p.set.subject, p.id, p.category, p.persona, p.intent, p.trigger, p.text, p.findings.map(f => f.check).join("; "), p.findings.map(f => f.message).join("; ")])];
  const node = el("div", {class: "stack"}, heading("Prompts", "Every prompt in order. Select an ID in a problem to jump to that prompt."),
    el("div", {class: "row"},
      el("input", {type: "search", placeholder: "Search text, ID or persona", value: S.filter.q, "aria-label": "Search", oninput: e => { S.filter.q = e.target.value; fill(); }}),
      pick("check", "All checks", ["persona_use", "intent_trigger", "repetition", "similarity", "length", "contradiction", "human_likeness"].map(n => [n, CHECKS[n][0]])),
      pick("type", "All types", ["keyword", "standard", "conversational"].map(n => [n, n])),
      el("label", {class: "switch"}, el("input", {type: "checkbox", checked: S.filter.flagged, onchange: e => { S.filter.flagged = e.target.checked; fill(); }}), el("i"), "Flagged only"),
      el("span", {class: "grow"}), total,
      el("button", {onclick: () => download(`findings_${S.split}.csv`, csv(exportRows()), "text/csv")}, "Export CSV"),
      el("button", {onclick: () => download(`findings_${S.split}.json`, JSON.stringify(filtered().map(({set, ...p}) => ({domain: set.subject, ...p})), null, 2), "application/json")}, "Export JSON")),
    el("div", {class: "panel scroll"}, el("table", {}, el("thead", {}, el("tr", {}, ["#", "ID", "Type", "Prompt", "Problems"].map(h => el("th", {}, h)))), body)));
  fill();
  return node;
}

/* ---------- test bench: write anything, the engine works out the rest ---------- */
const KINDS = {who: "Who is asking", goal: "What they want", reason: "Why now", ask: "The question"};
function xray(text, marks) {
  const owner = new Array(text.length).fill("");
  for (const m of [...marks].sort((a, b) => (b.end - b.start) - (a.end - a.start))) owner.fill(m.kind, m.start, m.end);
  const out = []; let i = 0;
  while (i < text.length) {
    let j = i; while (j < text.length && owner[j] === owner[i]) j++;
    out.push(owner[i] ? el("mark", {class: "m-" + owner[i], title: KINDS[owner[i]]}, text.slice(i, j)) : text.slice(i, j)); i = j;
  }
  return el("blockquote", {class: "xray"}, out);
}
function resultCard(r, n, many) {
  const colourFor = r.score >= 85 ? "--clean" : r.score >= 55 ? "--warn" : "--bad", v = r.review;
  const section = (title, items) => items.length ? [el("h3", {style: "margin-top:14px"}, title), ...items] : [];
  const finding = colour => x => el("div", {class: "finding", style: `--c:var(${colour})`}, el("b", {}, x.title), el("div", {}, x.advice));
  return el("div", {class: "panel"},
    el("div", {class: "row"}, many ? el("b", {}, "Line " + n) : null, el("span", {class: "tag", style: "--c:var(--iris)"}, r.topic.name),
      el("span", {class: "tag"}, `${r.type}: ${r.type_reason}`), el("span", {class: "grow"}), el("span", {class: "verdict", style: `--c:var(${colourFor})`}, `${r.score} / 100`)),
    meter(r.score / 100, `var(${colourFor})`), xray(r.text, r.highlight),
    el("div", {class: "needs"}, r.needs.map(x => el("div", {class: "need " + x.status}, el("b", {}, (x.status === "ok" ? "✓ " : x.status === "missing" ? "✕ " : "○ ") + x.name), el("span", {}, x.detail)))),
    el("div", {class: "review"}, el("h3", {style: `color:var(${colourFor})`}, v.verdict), el("p", {}, v.summary)),
    section("Fix first", v.fixes.map(finding("--bad"))),
    section("Polish", v.polish.map(finding("--warn"))),
    section(r.topic.code ? "Details that help for this topic" : "Details that help", v.details.map(d => el("div", {class: "finding", style: `--c:var(${d.present ? "--clean" : "--line"})`}, (d.present ? "✓ Has " : "○ Could add ") + d.name))),
    section("Working well", v.strengths.map(t => el("div", {class: "finding", style: "--c:var(--clean)"}, t))),
    section("Closest prompts already on file", r.nearest.map(x => el("button", {class: "near", onclick: () => openStored(x.code, x.id)}, el("b", {}, `${x.id}  ${x.score.toFixed(2)}`), el("span", {}, x.text)))));
}
async function openStored(code, id) {
  if (S.split !== "dev") { S.split = "dev"; S.upload = null; S.confirmed = false; await runAudit(false); }
  openPrompt(code, id);
}
function benchView() {
  const B = S.bench, out = el("div", {class: "stack", "aria-live": "polite"});
  let timer, seq = 0, last = null;
  const draw = () => {
    if (!last) return out.replaceChildren(el("div", {class: "panel"}, el("p", {class: "mute"}, "Start typing. The topic, type, facts, goal and gaps are worked out as you go. Put several prompts on separate lines to compare them.")));
    const many = last.results.length > 1;
    out.replaceChildren(
      many && last.together.length ? el("div", {class: "panel"}, el("h3", {}, "Across your lines"), last.together.map(t => el("div", {class: "finding", style: "--c:var(--rose)"}, t))) : "",
      ...last.results.map((r, i) => resultCard(r, i + 1, many)));
  };
  const run = guard(async () => {
    const mine = ++seq;
    if (!B.text.trim()) { last = null; return draw(); }
    const r = await api("/api/understand", {text: B.text, brief: B.brief, upload: null, replies: []});
    if (mine === seq) { last = r; draw(); }
  });
  const overlap = (a, b) => { const x = new Set(a.toLowerCase().match(/\w+/g)), y = new Set(b.toLowerCase().match(/\w+/g)); return [...x].filter(w => y.has(w)).length / (x.size || 1); };
  const later = () => {
    if (B.from && overlap(B.from, B.text) < .5) { B.from = ""; B.brief = ""; note.value = ""; }
    clearTimeout(timer); timer = setTimeout(run, 250);
  };

  const note = el("input", {type: "text", "aria-label": "What it should reflect (optional)", placeholder: "Optional: what should it reflect? e.g. age 45, budget 900, wants lower cost, because contract ending", value: B.brief, oninput: e => { B.brief = e.target.value; B.from = ""; later(); }});
  const area = el("textarea", {class: "bigbox", rows: "5", "aria-label": "Your prompts", placeholder: "Type or paste any prompt, on any topic. One per line.", oninput: e => { B.text = e.target.value; later(); }}, B.text);
  const node = el("div", {class: "stack"}, heading("Test bench", "Write anything. The engine reads it and says what it has and what it needs."),
    el("div", {class: "panel stack"}, area,
      note,
      el("div", {class: "row"}, Object.entries(KINDS).map(([k, v]) => el("mark", {class: "m-" + k}, v)), el("span", {class: "grow"}), el("button", {onclick: () => { B.text = ""; B.brief = ""; render(); }}, "Clear"))),
    out);
  draw(); run();
  return node;
}

/* ---------- similarity ---------- */
function similarityView() {
  if (S.split === "holdout") return empty("Calibration is closed on holdout", "Choose dev or spread to inspect similar pairs.");
  const code = S.domain === "all" ? (S.simCode || S.data.sets[0].code) : S.domain, out = el("div", {class: "panel"}, el("p", {class: "mute"}, "Comparing prompts..."));
  const set = S.data.sets.find(s => s.code === code) || S.data.sets[0];
  guard(async () => {
    const r = await api("/api/pairs", {code: set.code}), c = r.calibration;
    out.replaceChildren(el("h2", {}, "Closest pairs"), el("p", {class: "mute"}, `Pairs scoring ${r.threshold} or more are flagged. Only prompts with the same persona, intent, trigger and type are compared.`),
      c && c.suggested ? el("div", {class: "row"}, el("span", {}, `Labels suggest a threshold of ${c.suggested} (weakest planted pair ${c.planted_weakest}, closest clean pair ${c.clean_highest}).`),
        el("button", {onclick: () => { S.overrides.similarity = c.suggested; runAudit(); }}, "Use it")) : c && c.planted_weakest !== null ? el("p", {class: "mute"}, `No clean threshold exists: a clean pair (${c.clean_highest}) scores as high as a planted one (${c.planted_weakest}).`) : null,
      ...r.pairs.map(p => el("div", {class: "pair"}, el("div", {class: "row"}, el("b", {}, p.score.toFixed(2)), el("span", {class: "tag", style: `--c:var(${p.score >= r.threshold ? "--bad" : "--clean"})`}, p.score >= r.threshold ? "flagged" : "allowed")),
        meter(p.score, p.score >= r.threshold ? "var(--bad)" : "var(--lime)"), [[p.a, p.a_text], [p.b, p.b_text]].map(([id, text]) => el("p", {}, el("button", {onclick: () => openPrompt(set.code, id)}, id), " " + text)))),
      r.pairs.length ? "" : el("p", {class: "mute"}, "No comparable pairs in this set."));
  })();
  return el("div", {class: "stack"}, heading("Similarity", "Find prompts that say the same thing in different words."),
    el("div", {class: "row"}, el("select", {"aria-label": "Domain to compare", onchange: e => { S.simCode = e.target.value; if (S.domain !== "all") { S.domain = e.target.value; syncBar(); } render(); }}, S.data.sets.map(s => el("option", {value: s.code, selected: s.code === set.code}, s.subject)))), out);
}

/* ---------- model review ---------- */
function modelView() {
  const covered = sets().reduce((a, s) => a + s.model_coverage, 0), total = rows().length;
  const box = el("textarea", {rows: "7", "aria-label": "Model reply", placeholder: 'Paste the JSON reply here, for example [{"id":"bank-dev-001","contradiction":false,"human_likeness":4}]'});
  const list = el("div", {}, el("p", {class: "mute"}, "Preparing batches..."));
  guard(async () => {
    const all = (await api("/api/batches")).batches.filter(b => S.domain === "all" || b.name.startsWith(S.domain + "_"));
    S.batches = all;
    list.replaceChildren(...all.map(b => el("div", {class: "row", style: "padding:5px 0"}, el("span", {}, `${b.subject}, batch ${Number(b.name.split("_").pop())}`), el("span", {class: "grow"}),
      el("button", {onclick: guard(async () => { await navigator.clipboard.writeText(b.text); toast("Batch copied. Paste it into your model chat."); })}, "Copy"),
      el("button", {onclick: () => download(b.name + ".txt", b.text)}, "Download"))));
  })();
  const apply = async texts => {
    const before = S.replies; S.replies = [...before, ...texts];
    try { await runAudit(false); toast("Model replies applied."); } catch (e) { S.replies = before; throw e; }
  };
  return el("div", {class: "stack"}, heading("Model review", "A language model judges contradiction and human-likeness. Fault labels are never sent to it."),
    el("div", {class: "panel"}, el("div", {class: "row"}, el("b", {}, `${covered} of ${total} prompts reviewed`), el("span", {class: "grow"}),
     
      S.replies.length ? el("button", {onclick: guard(async () => { S.replies = []; await runAudit(false); })}, "Remove replies") : null), meter(total ? covered / total : 0, "var(--iris)"),
      covered && covered < total ? el("p", {class: "mute"}, "Scores for these two checks are incomplete until every batch is applied.") : null),
    el("div", {class: "cols"},
      el("div", {class: "panel"}, el("h2", {}, "Step 1: send a batch"), el("p", {class: "mute"}, "Copy each batch into any chat model you are allowed to use."), list),
      el("div", {class: "panel stack"}, el("h2", {}, "Step 2: paste the reply"), box, el("div", {class: "row"}, el("button", {class: "primary", onclick: guard(async () => { if (!box.value.trim()) return toast("Paste a reply first."); await apply([box.value]); })}, "Apply reply")))));
}

/* ---------- human ratings ---------- */
function ratingsView() {
  const list = el("div", {}), result = el("div", {});
  const name = el("input", {type: "text", placeholder: "Your name", "aria-label": "Your name"});
  const show = () => {
    const r = S.ratingResult; if (!r) return;
    result.replaceChildren(el("dl", {class: "facts"}, [["Raters", r.raters], ["Prompts rated by everyone", r.prompts], ["Average human rating", r.mean],
      ["Average gap between raters", r.gap ?? "needs two raters"], ["Raters within 1 point", r.within_one === null ? "needs two raters" : pct(r.within_one)],
      ["Model against humans, correlation", r.model ? r.model.correlation : "add model replies"], ["Model within 1 point", r.model ? pct(r.model.within_one) : "add model replies"]]
      .map(([k, v]) => [el("dt", {}, k), el("dd", {}, String(v))])));
  };
  guard(async () => {
    S.sample = (await api("/api/rating-sample")).prompts;
    list.replaceChildren(...S.sample.map(p => {
      const stars = el("div", {class: "stars", role: "group", "aria-label": "Rating for " + p.id});
      const paint = () => [...stars.children].forEach((s, i) => { const on = i < (S.stars[p.id] || 0); s.classList.toggle("on", on); s.setAttribute("aria-pressed", String(S.stars[p.id] === i + 1)); });
      for (let n = 1; n <= 5; n++) stars.append(el("button", {"aria-label": `${n} of 5`, onclick: () => { S.stars[p.id] = n; paint(); }}, "★"));
      paint();
      return el("div", {class: "pair"}, el("div", {}, p.text), stars);
    }));
  })();
  show();
  const files = el("input", {type: "file", accept: ".csv", multiple: true, "aria-label": "Rater files", onchange: guard(async e => {
    const picked = await Promise.all([...e.target.files].map(async f => ({name: f.name, csv: await f.text()})));
    S.ratingResult = await api("/api/compare-ratings", {files: picked}); show();
  })});
  return el("div", {class: "stack"}, heading("Human ratings", "Do the prompts sound like a person typed them? 1 is clearly machine-written, 5 is clearly a real person."),
    el("div", {class: "cols"},
      el("div", {class: "panel"}, el("h2", {}, "Rate 20 prompts"), el("p", {class: "mute"}, "Judge the wording only, on your own. Then download your file."), list,
        el("div", {class: "row", style: "margin-top:12px"}, name, el("button", {class: "primary", onclick: () => {
          const done = (S.sample || []).filter(p => S.stars[p.id]);
          if (!done.length) return toast("Rate at least one prompt first.");
          const who = (name.value.trim() || "me").replace(/[^\p{L}\p{N}_-]+/gu, "_");
          download(`rater_${who}.csv`, csv([["id", "prompt", "rating_1_to_5", "comment"], ...done.map(p => [p.id, p.text, S.stars[p.id], ""])]), "text/csv");
        }}, "Download my ratings"))),
      el("div", {class: "panel stack"}, el("h2", {}, "Compare raters"), el("p", {class: "mute"}, "Choose everyone's rater files together."), files, result)));
}

/* ---------- domains ---------- */
function domainsView() {
  return el("div", {class: "stack"}, heading("Domains", "Each domain has its own personas, intents, triggers and rules. Upload your own set to add one."),
    el("div", {class: "cols"}, sets().map(s => el("div", {class: "panel"},
      el("h2", {}, s.subject), el("p", {class: "mute"}, `${s.prompts.length} prompts. ${s.rules && !S.auto ? "Hand-written rules." : "Automatic rules."}`),
      s.personas.map(p => el("div", {style: "margin-bottom:10px"}, el("b", {}, p.description), el("div", {class: "mute"}, Object.entries(p.attributes).map(([k, v]) => `${words(k)}: ${v.join(", ")}`).join(" | ")))),
      el("div", {}, s.intents.map(x => el("span", {class: "tag", style: "--c:var(--iris)"}, x)), s.triggers.map(x => el("span", {class: "tag", style: "--c:var(--warn)"}, x))),
      el("div", {class: "row", style: "margin-top:12px"}, el("button", {onclick: () => { S.domain = s.code; syncBar(); location.hash = "map"; render(); }}, "Show on map"),
        el("button", {onclick: guard(async () => download(`${s.code}_prompt_set.json`, JSON.stringify((await api("/api/dataset", {code: s.code})).set, null, 1), "application/json"))}, "Download set"),
        el("button", {onclick: guard(async () => download(`${s.code}_labels.json`, JSON.stringify((await api("/api/dataset", {code: s.code})).labels, null, 1), "application/json"))}, "Download labels"))))));
}

/* ---------- tuning ---------- */
function tuningView() {
  if (S.split === "holdout") return empty("Thresholds are locked on holdout", "The final test always runs with the saved thresholds, so nobody can tune against it.");
  const c = S.meta.config;
  const slider = (key, label, min, max, step, base) => {
    const value = S.overrides[key] ?? base, out = el("output", {}, String(value));
    return el("label", {class: "slider"}, label, out, el("input", {type: "range", min, max, step, value, oninput: e => out.textContent = e.target.value,
      onchange: guard(async e => { S.overrides[key] = Number(e.target.value); await runAudit(false); })}));
  };
  return el("div", {class: "stack"}, heading("Tuning", "Move a threshold and every score is recalculated. Changes last until you reload the page."),
    el("div", {class: "panel form"},
      slider("similarity", "Similarity threshold", .2, .99, .01, c.similarity.threshold.lexical),
      slider("opening_words", "Words in a repeated opening", 2, 8, 1, c.repetition.opening_words),
      slider("closing_words", "Words in a repeated ending", 2, 8, 1, c.repetition.closing_words),
      slider("min_count", "Repeats before flagging", 2, 20, 1, c.repetition.min_count),
      slider("max_share", "Largest share one value may take", .2, 1, .05, c.spread.max_share),
      slider("min_prompts", "Prompts needed to judge spread", 2, 100, 1, c.spread.min_prompts)),
    el("div", {class: "row"}, el("label", {class: "switch"}, el("input", {type: "checkbox", checked: S.overrides.same_group ?? c.similarity.same_group, onchange: guard(async e => { S.overrides.same_group = e.target.checked; await runAudit(false); })}), el("i"), "Only compare prompts that share persona, intent, trigger and type"),
      el("button", {onclick: guard(async () => { S.overrides = {}; await runAudit(false); })}, "Reset to saved values")));
}

/* ---------- guide ---------- */
function guideView() {
  const table = (head, body) => el("div", {class: "panel scroll"}, el("table", {}, el("thead", {}, el("tr", {}, head.map(h => el("th", {}, h)))), el("tbody", {}, body.map(r => el("tr", {}, r.map(v => el("td", {}, v)))))));
  return el("div", {class: "stack"}, heading("How it works", "Every check is explainable. The same input gives the same rule-based result."),
    table(["Check", "What it asks"], Object.values(CHECKS).map(c => [c[0], c[2]])),
    table(["Term", "Meaning"], [["Persona", "The kind of person the prompt is written for"], ["Attribute", "A fact about them, such as age or monthly spend"], ["Intent", "What they want"], ["Trigger", "Why they are asking now"],
      ["Prompt set", "dev for building, spread for the lopsided-values test, holdout for the final test"], ["Prompt type", "keyword 4-10 words, standard 10-28, conversational 8-35"]]),
    el("div", {class: "panel"}, el("h2", {}, "Limits to keep in mind"),
      el("p", {}, "All data is synthetic. The rules and the test data were written together, so scores on these sets are likely higher than on prompts from real use."),
      el("p", {}, "Rule checks match words and patterns. They cannot see contradictions, which is why that check uses a language model."),
      el("p", {}, "Uploaded sets are scored with automatic rules. They are processed in memory and not saved.")));
}

/* ---------- shell ---------- */
const RENDER = {map: mapView, scorecard: scorecardView, prompts: promptsView, bench: benchView, similarity: similarityView,
  model: modelView, ratings: ratingsView, domains: domainsView, tuning: tuningView, guide: guideView};
function render() {
  S.view = RENDER[location.hash.slice(1)] ? location.hash.slice(1) : "map";
  sky = null; $("tip").classList.remove("on");
  $("nav").replaceChildren(...Object.entries(VIEWS).map(([k, v]) => el("a", {href: "#" + k, "aria-current": k === S.view ? "page" : null}, v,
    k === "prompts" && S.data ? el("b", {}, String(view().prompts)) : null)));
  $("nav").querySelector('a[href="#prompts"]').addEventListener("click", () => { S.filter = ALL_PROMPTS(); if (S.view === "prompts") render(); });
  if (S.data) $("view").replaceChildren(RENDER[S.view]());
}
function syncBar() {
  $("splits").replaceChildren(...["dev", "spread", "holdout"].map(s => el("button", {"aria-pressed": String(S.split === s), onclick: () => chooseSplit(s)}, s)));
  const list = S.data ? S.data.sets : [];
  if (S.domain !== "all" && !list.some(s => s.code === S.domain)) S.domain = "all";
  $("domain").replaceChildren(el("option", {value: "all"}, "All domains"), ...list.map(s => el("option", {value: s.code, selected: s.code === S.domain}, s.subject)));
}
async function runAudit(announce = true) {
  $("view").classList.add("spin"); $("run").disabled = true;
  try {
    S.data = await api("/api/analyze");
    syncBar(); render();
    if (announce) toast(`Checked ${S.data.totals.prompts} prompts. ${S.data.totals.flagged} need attention.`);
  } finally { $("view").classList.remove("spin"); $("run").disabled = false; }
}
const chooseSplit = guard(async split => {
  if (split === "holdout" && !confirm("Holdout is the final test. Run it once and do not tune anything afterwards.\n\nRun it now?")) return;
  const before = {split: S.split, upload: S.upload, confirmed: S.confirmed};
  Object.assign(S, {split, upload: null, confirmed: split === "holdout"});
  try { await runAudit(); } catch (e) { Object.assign(S, before); syncBar(); throw e; }
});
$("domain").addEventListener("change", e => { S.domain = e.target.value; render(); });
$("auto").addEventListener("change", guard(async e => { S.auto = e.target.checked; await runAudit(); }));
$("run").addEventListener("click", guard(() => runAudit()));
$("upload").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", guard(async e => {
  const files = [...e.target.files]; e.target.value = "";
  const parsed = await Promise.all(files.map(async f => { try { return JSON.parse(await f.text()); } catch (x) { throw new Error(f.name + " is not valid JSON."); } }));
  const set = parsed.find(j => j && !Array.isArray(j) && j.prompts), labels = parsed.find(Array.isArray) || null;
  if (!set) throw new Error("Choose a prompt_set.json file. You can add its labels.json at the same time.");
  const before = {upload: S.upload, split: S.split, confirmed: S.confirmed};
  Object.assign(S, {upload: {set, labels}, split: "upload", confirmed: false});
  try { await runAudit(); } catch (x) { Object.assign(S, before); syncBar(); throw x; }
}));
$("theme").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next; try { localStorage.setItem("theme", next); } catch (e) {}
  render();
});
$("scrim").addEventListener("click", closeDrawer);
addEventListener("keydown", e => { if (e.key === "Escape") closeDrawer(); });
addEventListener("hashchange", () => { closeDrawer(); render(); });
try { const t = localStorage.getItem("theme"); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
(guard(async () => {
  syncBar(); render();
  S.meta = await (await fetch("/api/meta")).json();
  await runAudit(false);
}))();

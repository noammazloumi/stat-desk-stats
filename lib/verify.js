// Stats you can trust on air:
//  1. invariants(snap): checks a new stats file against itself (records add up, no impossible numbers). A file that fails is refused.
//  2. espnCheck(snap, espn): compares the newest week's box scores (scores, passing, rushing, receiving) with ESPN's.
//     Players whose numbers disagree are flagged, and their cards are held until someone looks.
//  3. stamp(cards, info): every card says how current it is ("Through Week 13", "Live · so far") and carries any warning.
"use strict";

const norm = (s) => String(s || "").toLowerCase().replace(/\b(jr|sr|ii|iii|iv|v)\b\.?/g, "").replace(/[^a-z]/g, "");
const num = (x) => { const n = parseFloat(String(x == null ? "" : x).replace(/,/g, "")); return isNaN(n) ? null : n; };

/* ---------- 1. a stats file must agree with itself ---------- */
function invariants(snap) {
  const why = []; if (!snap || !snap.meta) return ["no season info"];
  const cur = +snap.meta.season, wk = +snap.meta.through_week;
  if (!(wk >= 0 && wk <= 22)) why.push("through Week " + snap.meta.through_week + " is not a real week");
  const tally = {};
  (snap.games || []).forEach((g) => { if (+g[0] !== cur || g[2] !== "REG" || g[5] == null || g[7] == null) return;
    const as = +g[5], hs = +g[7]; [[g[4], as, hs], [g[6], hs, as]].forEach(([t, pf, pa]) => { const r = tally[t] || (tally[t] = [0, 0, 0]); r[pf > pa ? 0 : pf < pa ? 1 : 2]++; }); });
  let off = 0; const offTeams = [];
  Object.keys(snap.teams || {}).forEach((ab) => { const m = /^(\d+)-(\d+)(?:-(\d+))?$/.exec(String((snap.teams[ab] || {}).record || "")); if (!m) return;
    const r = tally[ab] || [0, 0, 0]; if (+m[1] !== r[0] || +m[2] !== r[1] || +(m[3] || 0) !== r[2]) { off++; offTeams.push(ab + " " + m[0] + " vs games " + r.join("-")); } });
  if (off > 2) why.push(off + " team records don't match their games (" + offTeams.slice(0, 2).join("; ") + ")");
  const LIM = { yards: 7000, games: 21, td: 70 }; let silly = 0, ex = "";
  Object.values(snap.players || {}).forEach((p) => { const s = p.season || {}; ["yards", "games", "td"].forEach((k) => { const v = +s[k]; if (s[k] != null && (v < 0 || v > LIM[k])) { silly++; ex = ex || p.name + " " + k + " " + s[k]; } }); });
  if (silly) why.push(silly + " impossible season numbers (" + ex + ")");
  const k = knownCheck(snap); if (k.bad.length) why.push("known numbers wrong: " + k.bad.slice(0, 2).join("; "));
  return why;
}
/* official numbers checked by hand: a rebuild that gets any of these wrong is broken, so it is refused */
const KNOWN = [["Saquon Barkley", 2024, { yds: 2005, td: 13 }], ["Ja'Marr Chase", 2024, { yds: 1708, td: 17, rec: 127 }], ["Joe Burrow", 2024, { yds: 4918, td: 43 }], ["Derrick Henry", 2024, { yds: 1921, td: 16 }],
  ["Lamar Jackson", 2024, { yds: 4172, td: 41 }], ["Justin Jefferson", 2024, { yds: 1533, td: 10, rec: 103 }], ["Cooper Kupp", 2021, { yds: 1947, td: 16, rec: 145 }], ["Jonathan Taylor", 2021, { yds: 1811, td: 18 }],
  ["Patrick Mahomes", 2021, { yds: 4839, td: 37 }], ["Derrick Henry", 2019, { yds: 1540, td: 16 }], ["Lamar Jackson", 2019, { yds: 3127, td: 36 }], ["Ja'Marr Chase", 2021, { yds: 1455, td: 13, rec: 81 }]];
function knownCheck(snap) {
  const byName = {}; Object.values(snap.players || {}).forEach((p) => { byName[p.name] = byName[p.name] || p; });
  const bad = []; let checked = 0;
  KNOWN.forEach(([n, yr, want]) => { const p = byName[n]; if (!p || !Array.isArray(p.seasons)) return; const r = p.seasons.find((x) => +x.season === yr); if (!r) return; checked++;
    Object.keys(want).forEach((k) => { if (r[k] != null && +r[k] !== want[k]) bad.push(n + " " + yr + " " + k + " " + r[k] + " (should be " + want[k] + ")"); }); });
  return { checked, bad };
}

/* ---------- 2. second source: ESPN box scores for the newest week in the data ---------- */
function parseLine(line) { // "21/40, 220 yds, 1 TD, 0 INT; 5 rush for 18" · "10 car, 46 yds, 1 TD; 2 rec, 10 yds" · "4 rec on 6 tgt, 77 yds, 1 TD"
  const o = {}; String(line || "").split(";").forEach((part) => { part = part.trim(); let m;
    if ((m = /^(\d+)\/(\d+), (-?\d+) yds(?:, (\d+) TD)?(?:, (\d+) INT)?/.exec(part))) o.pass = { c: +m[1], a: +m[2], y: +m[3], td: +(m[4] || 0), int: +(m[5] || 0) };
    else if ((m = /^(\d+) rush for (-?\d+)/.exec(part))) o.rush = { n: +m[1], y: +m[2] };
    else if ((m = /^(\d+) car, (-?\d+) yds(?:, (\d+) TD)?/.exec(part))) o.rush = { n: +m[1], y: +m[2], td: +(m[3] || 0) };
    else if ((m = /^(\d+) rec(?: on \d+ tgt)?, (-?\d+) yds(?:, (\d+) TD)?/.exec(part))) o.rec = { n: +m[1], y: +m[2], td: +(m[3] || 0) }; });
  return o;
}
function espnLines(box) { // ESPN box score player rows -> same shape, by team|name
  const out = {};
  (box.players || []).forEach((p) => { const k = p.team + "|" + norm(p.name), o = out[k] || (out[k] = { name: p.name, team: p.team }), s = p.stats || {};
    if (p.cat === "passing") { const ca = /^(\d+)\/(\d+)$/.exec(String(s["C/ATT"] || "")); o.pass = { c: ca ? +ca[1] : null, a: ca ? +ca[2] : null, y: num(s.YDS), td: num(s.TD), int: num(s.INT) }; }
    else if (p.cat === "rushing") o.rush = { n: num(s.CAR), y: num(s.YDS), td: num(s.TD) };
    else if (p.cat === "receiving") o.rec = { n: num(s.REC), y: num(s.YDS), td: num(s.TD) }; });
  return out;
}
function compareBox(snap, box, week) {
  const cur = +snap.meta.season, res = { checked: 0, mismatches: [] };
  const g = (snap.games || []).find((x) => +x[0] === cur && +x[1] === +week && x[4] === box.away && x[6] === box.home);
  if (g && box.home_score != null && (+g[5] !== +box.away_score || +g[7] !== +box.home_score)) res.mismatches.push({ kind: "score", team: box.home, opp: box.away, week, stat: "final score", ours: g[4] + " " + g[5] + ", " + g[6] + " " + g[7], espn: box.away + " " + box.away_score + ", " + box.home + " " + box.home_score });
  const idx = {}; Object.values(snap.players || {}).forEach((p) => { if (p.team === box.home || p.team === box.away) idx[p.team + "|" + norm(p.name)] = p; });
  const E = espnLines(box);
  Object.keys(E).forEach((k) => { const e = E[k], p = idx[k]; if (!p) return; const w = (p.weeks || []).find((x) => +x.week === +week && !x.fresh); if (!w) return;
    const o = parseLine(w.line); res.checked++;
    const cmp = (grp, f, label, tol) => { if (!e[grp] || e[grp][f] == null) return; if (!o[grp]) return; const ours = o[grp][f]; if (ours == null) return; /* a stat type our line leaves out (a receiver's one carry) is not compared */ if (Math.abs(+ours - +e[grp][f]) > tol) res.mismatches.push({ kind: "player", name: p.name, team: p.team, week, stat: label, ours: +ours, espn: +e[grp][f] }); };
    cmp("pass", "y", "passing yards", 2); cmp("pass", "td", "passing TDs", 0); cmp("pass", "int", "interceptions", 0);
    cmp("rush", "y", "rushing yards", 2); cmp("rec", "y", "receiving yards", 2); cmp("rec", "n", "catches", 0);
    if (e.rush && e.rush.td != null && o.rush && o.rush.td != null) cmp("rush", "td", "rushing TDs", 0);
    if (e.rec && e.rec.td != null && o.rec) cmp("rec", "td", "receiving TDs", 0); });
  return res;
}
async function espnCheck(snap, espn, opts) {
  opts = opts || {}; const cur = +snap.meta.season, week = +snap.meta.through_week, out = { at: new Date().toISOString(), built: snap.meta.built || null, season: cur, week, games: 0, checked: 0, mismatches: [], errors: 0 };
  const games = (snap.games || []).filter((g) => +g[0] === cur && +g[1] === week && g[2] === "REG" && g[5] != null);
  const dates = [...new Set(games.map((g) => String(g[3]).replace(/-/g, "")))];
  const events = [];
  for (const d of dates) { try { (await espn.fetchScoreboardOn(d)).forEach((e) => events.push(e)); } catch (e) { out.errors++; } }
  for (const g of games) {
    if (opts.stop && opts.stop()) { out.stopped = true; break; }
    const ev = events.find((e) => e.away === g[4] && e.home === g[6] && e.state === "post"); if (!ev) continue;
    try { const box = await espn.fetchBox(ev.id); const r = compareBox(snap, box, week); out.games++; out.checked += r.checked; r.mismatches.forEach((m) => out.mismatches.push(m)); }
    catch (e) { out.errors++; }
    await new Promise((r) => setTimeout(r, 250)); // gentle on ESPN
  }
  return out;
}

/* ---------- 3. every card says how current it is, and carries any warning ---------- */
function stamp(cards, info) {
  info = info || {}; const wk = info.week, fresh = info.fresh || [], V = info.verify, stale = info.stale || (() => false);
  const flagged = {}; ((V && V.mismatches) || []).forEach((m) => { if (m.kind === "player") (flagged[m.name] = flagged[m.name] || []).push(m); else { (flagged["team:" + m.team] = flagged["team:" + m.team] || []).push(m); (flagged["team:" + m.opp] = flagged["team:" + m.opp] || []).push(m); } });
  (cards || []).forEach((c) => {
    if (!c || typeof c !== "object") return;
    const src = String(c.source || ""), teams = String(c.pteam || c.teams || "").toUpperCase().split(/[^A-Z]+/).filter(Boolean);
    const final = /after the game|\bfinal\b/i.test(src), live = !final && (!!c.live || /\blive\b|ESPN box score|in progress|so far/i.test(src));
    const freshT = teams.some((t) => fresh.some((f) => f.home === t || f.away === t));
    if (!c.asof && /^roster file$|injur/i.test(src)) c.asof = ""; else if (!c.asof) c.asof = final ? "Final (ESPN)" : live ? "Live · so far" : wk ? "Through Week " + wk + (freshT ? " + ESPN" : "") : "";
    if (!live && wk && teams.length && teams.some((t) => stale(t)) && !/not in yet/.test(c.asof)) c.asof += " (latest game not in yet)"; // numbers are right but a newer game exists
    const fl = (c.player && flagged[c.player]) || teams.map((t) => flagged["team:" + t]).find(Boolean);
    if (fl && fl.length) { const m = fl[0]; c.hold = true; c.check = "Check before airing: ESPN has " + (m.kind === "score" ? m.espn : m.name + " with " + m.espn + " " + m.stat) + " in Week " + m.week + ", these stats say " + m.ours + "."; }
  });
  return cards;
}

module.exports = { knownCheck, invariants, parseLine, espnLines, compareBox, espnCheck, stamp };

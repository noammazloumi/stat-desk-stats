/* Play-by-play splits for Stat Desk Live (no dependencies).
   - compact(csvText): nflverse play_by_play CSV text -> compact play table (saved as data/plays.json)
   - metrics(P):       ~60 ready-made team stats with league ranks, merged into the team-stats tool
   - query(P, f):      any split Claude asks for ("share of NYG rush yards allowed on scrambles"), with league rank
   Rush yards include QB scrambles, like the official NFL stat. */
"use strict";

var KEEP = ["game_id", "play_id", "season_type", "week", "posteam", "defteam", "play_type", "qtr", "down", "ydstogo", "yardline_100", "yards_gained", "qb_scramble", "qb_kneel", "qb_spike", "shotgun", "no_huddle", "run_location", "run_gap", "pass_location", "pass_length", "air_yards", "yards_after_catch", "complete_pass", "interception", "fumble_lost", "sack", "first_down", "touchdown", "epa", "success", "score_differential", "game_seconds_remaining", "qb_hit", "tackled_for_loss", "passer_player_name", "rusher_player_name", "receiver_player_name", "two_point_attempt", "season", "passer_player_id", "rusher_player_id", "receiver_player_id", "td_team", "passing_yards", "receiving_yards", "rushing_yards", "td_player_id", "qb_epa", "lateral_receiver_player_id", "lateral_receiving_yards", "lateral_rusher_player_id", "lateral_rushing_yards", "punter_player_name", "kick_distance", "punt_blocked", "fixed_drive_result", "posteam_score", "defteam_score"];
// compact row layout
var COLS = ["wk", "off", "def", "kind", "down", "togo", "yl", "qtr", "yds", "fd", "td", "epa", "suc", "sg", "nh", "dir", "gap", "plen", "air", "yac", "comp", "int", "fl", "sd", "gsr", "hit", "tfl", "n1", "n2", "mo", "pa", "scr", "rpo", "blz", "rush", "box", "bk", "pers", "dpers", "form", "cov", "id1", "id2", "cyd", "tdp", "qepa", "lid", "lyd"];
var FRANCHISE = { OAK: "LV", SD: "LAC", STL: "LA", LAR: "LA", JAC: "JAX" }; // older team codes -> today's team
var I = {}; COLS.forEach(function (c, i) { I[c] = i; });

function parseCsv(text, want) {
  // returns array of objects holding only the wanted columns; handles quoted fields
  var n = text.length, i = 0, rows = [], hdr = null, idx = null;
  var row = [], f = "", q = false, c;
  function endField() { row.push(f); f = ""; }
  function endRow() {
    endField();
    if (!hdr) { hdr = row; idx = {}; want.forEach(function (w) { var k = hdr.indexOf(w); if (k > -1) idx[w] = k; }); }
    else if (row.length > 1) { var o = {}; for (var w in idx) o[w] = row[idx[w]]; rows.push(o); }
    row = [];
  }
  while (i < n) {
    c = text.charCodeAt(i);
    if (q) {
      if (c === 34) { if (text.charCodeAt(i + 1) === 34) { f += '"'; i += 2; continue; } q = false; i++; continue; }
      f += text[i++]; continue;
    }
    if (c === 34) { q = true; i++; }
    else if (c === 44) { endField(); i++; }
    else if (c === 10) { endRow(); i++; }
    else if (c === 13) { i++; }
    else { f += text[i++]; }
  }
  if (f.length || row.length) endRow();
  return rows;
}
function num(x) { if (x === "" || x == null || x === "NA") return null; var v = +x; return isFinite(v) ? v : null; }

function compact(csvText, season, extra) {
  extra = extra || {};
  var recs = parseCsv(csvText, KEEP), names = [], nidx = {}, rows = [], maxWk = 0, punts = [], lastPunt = {};
  // FTN charting (play action, screens, RPO, motion, blitzes, box count, backs) and participation (personnel, formation, coverage), joined by game and play
  var ftn = {}, part = {}, nF = 0, nP = 0;
  if (extra.ftn) parseCsv(extra.ftn, ["nflverse_game_id", "nflverse_play_id", "n_offense_backfield", "n_defense_box", "is_motion", "is_play_action", "is_screen_pass", "is_rpo", "n_blitzers", "n_pass_rushers"]).forEach(function (r) { ftn[r.nflverse_game_id + "|" + parseInt(r.nflverse_play_id, 10)] = r; });
  if (extra.part) parseCsv(extra.part, ["nflverse_game_id", "play_id", "offense_formation", "offense_personnel", "defense_personnel", "defenders_in_box", "number_of_pass_rushers", "defense_man_zone_type"]).forEach(function (r) { if (r.offense_personnel) part[r.nflverse_game_id + "|" + parseInt(r.play_id, 10)] = r; });
  function cnt(str, pos) { var re = new RegExp("(\\d+) (?:" + pos + ")(?=,|$)", "g"), m, t = 0, x = String(str || ""); while ((m = re.exec(x))) t += +m[1]; return t; }
  function persOf(o) { if (!o) return ""; var rb = cnt(o, "RB") + cnt(o, "FB"), te = cnt(o, "TE"), wr = cnt(o, "WR"); return (rb + te + wr) >= 4 && (rb + te + wr) <= 6 ? "" + rb + te : ""; }
  function dpersOf(o) { if (!o) return ""; var dl = cnt(o, "DE|DT|NT|DL"), lb = cnt(o, "ILB|OLB|MLB|LB"), db = cnt(o, "CB|FS|SS|S|DB"); return dl + lb + db >= 9 ? dl + "-" + lb + "-" + db : ""; }
  function nm(s) { if (!s || s === "NA") return -1; var k = nidx[s]; if (k == null) { k = names.length; names.push(s); nidx[s] = k; } return k; }
  recs.forEach(function (r) {
    if (r.season_type !== "REG") return;
    if (season && String(r.season) !== String(season)) return;
    if (r.two_point_attempt === "1") return;
    var pt = r.play_type, kind;
    var lp = lastPunt[r.game_id]; // the drive after each punt: did the other team score, and how fast
    if (lp && r.posteam && pt !== "punt") { if (r.posteam === lp._rcv) { if (!lp.nx && r.fixed_drive_result && r.fixed_drive_result !== "NA") lp.nx = r.fixed_drive_result; if (r.touchdown === "1" && r.td_team === lp._rcv && lp.nxs == null) { var g2 = num(r.game_seconds_remaining); if (g2 != null && lp.gsr != null) lp.nxs = Math.round(lp.gsr - g2); } } else if (r.posteam === lp._pt && lp.nx) lastPunt[r.game_id] = null; }
    if (pt === "punt") { var kd = num(r.kick_distance); if (kd != null && r.punt_blocked !== "1" && r.punter_player_name && r.punter_player_name !== "NA" && r.posteam && r.defteam) { var o = { wk: num(r.week) || 0, team: FRANCHISE[r.posteam] || r.posteam, opp: FRANCHISE[r.defteam] || r.defteam, who: r.punter_player_name, d: kd, yl: num(r.yardline_100), q: num(r.qtr) || 0, gsr: num(r.game_seconds_remaining), ps: num(r.posteam_score), ds: num(r.defteam_score), nx: "", nxs: null, _pt: r.posteam, _rcv: r.defteam }; punts.push(o); lastPunt[r.game_id] = o; } return; }
    if (r.qb_kneel === "1") kind = "K"; else if (r.qb_spike === "1") kind = "S";
    else if (r.sack === "1") kind = "X"; else if (r.qb_scramble === "1") kind = "Z";
    else if (pt === "pass") kind = "P"; else if (pt === "run") kind = "R"; else return;
    if (!r.posteam || !r.defteam) return;
    if (FRANCHISE[r.posteam]) r.posteam = FRANCHISE[r.posteam]; if (FRANCHISE[r.defteam]) r.defteam = FRANCHISE[r.defteam];
    var wk = +r.week; if (wk > maxWk) maxWk = wk;
    var dirv = kind === "P" ? r.pass_location : r.run_location, dc = dirv === "left" ? "L" : dirv === "middle" ? "M" : dirv === "right" ? "R" : "";
    var gp = r.run_gap === "end" ? "E" : r.run_gap === "tackle" ? "T" : r.run_gap === "guard" ? "G" : "";
    var pl = r.pass_length === "short" ? "S" : r.pass_length === "deep" ? "D" : "";
    var n1 = kind === "P" || kind === "X" || kind === "S" ? r.passer_player_name : r.rusher_player_name;
    var n2 = kind === "P" ? r.receiver_player_name : "";
    var id1 = kind === "P" || kind === "X" || kind === "S" ? r.passer_player_id : r.rusher_player_id, id2 = kind === "P" ? r.receiver_player_id : "";
    var epa = num(r.epa), key = r.game_id + "|" + parseInt(r.play_id, 10), f = ftn[key], q = part[key];
    if (f) nF++; if (q) nP++;
    var tf = function (v) { return v === "TRUE" ? 1 : v === "FALSE" ? 0 : null; }, pos = function (v) { var x = num(v); return x && x > 0 ? x : null; };
    var rushN = f ? pos(f.n_pass_rushers) : null, boxN = f ? pos(f.n_defense_box) : null;
    if (rushN == null && q) rushN = pos(q.number_of_pass_rushers); if (boxN == null && q) boxN = pos(q.defenders_in_box);
    var blz = f && rushN != null ? num(f.n_blitzers) : null;
    var mz = q && q.defense_man_zone_type ? (/MAN/i.test(q.defense_man_zone_type) ? "man" : /ZONE/i.test(q.defense_man_zone_type) ? "zone" : "") : "";
    var ydsC = kind === "P" ? (num(r.passing_yards) != null ? num(r.passing_yards) : (r.complete_pass === "1" ? num(r.yards_gained) || 0 : 0)) : (kind === "R" || kind === "Z" || kind === "K") && num(r.rushing_yards) != null ? num(r.rushing_yards) : num(r.yards_gained) || 0;
    rows.push([wk, r.posteam, r.defteam, kind, num(r.down) || 0, num(r.ydstogo) || 0, num(r.yardline_100) == null ? 50 : num(r.yardline_100), num(r.qtr) || 0, ydsC,
      r.first_down === "1" ? 1 : 0, r.touchdown === "1" && (!r.td_team || r.td_team === "NA" || FRANCHISE[r.td_team] === r.posteam || r.td_team === r.posteam) ? 1 : 0, epa == null ? null : Math.round(epa * 1000) / 1000, r.success === "1" ? 1 : r.success === "0" ? 0 : null,
      r.shotgun === "1" ? 1 : 0, r.no_huddle === "1" ? 1 : 0, dc, gp, pl, num(r.air_yards), num(r.yards_after_catch), r.complete_pass === "1" ? 1 : 0, r.interception === "1" ? 1 : 0, r.fumble_lost === "1" ? 1 : 0,
      num(r.score_differential) || 0, num(r.game_seconds_remaining) == null ? 0 : num(r.game_seconds_remaining), r.qb_hit === "1" ? 1 : 0, r.tackled_for_loss === "1" ? 1 : 0, nm(n1), nm(n2),
      f ? tf(f.is_motion) : null, f ? tf(f.is_play_action) : null, f ? tf(f.is_screen_pass) : null, f ? tf(f.is_rpo) : null, blz, rushN, boxN, f ? pos(f.n_offense_backfield) : null,
      q ? persOf(q.offense_personnel) : "", q ? dpersOf(q.defense_personnel) : "", q && q.offense_formation ? String(q.offense_formation).toLowerCase() : "", mz, nm(id1), nm(id2), kind === "P" ? (num(r.receiving_yards) || 0) : 0, nm(r.td_player_id), num(r.qb_epa) == null ? null : Math.round(num(r.qb_epa) * 1000) / 1000, nm(kind === "P" ? r.lateral_receiver_player_id : r.lateral_rusher_player_id), kind === "P" ? num(r.lateral_receiving_yards) : num(r.lateral_rushing_yards)]);
  });
  var scr = rows.filter(function (r) { return r[3] === "R" || r[3] === "Z" || r[3] === "P" || r[3] === "X"; }).length || 1;
  punts.forEach(function (o) { delete o._pt; delete o._rcv; });
  return { season: season || null, through_week: maxWk, cols: COLS, names: names, rows: rows, punts: punts.map(function (o) { return [o.wk, o.team, o.opp, o.who, o.d, o.yl, o.q, o.gsr, o.ps, o.ds, o.nx, o.nxs]; }), puntCols: ["wk", "team", "opp", "who", "d", "yl", "q", "gsr", "ps", "ds", "nx", "nxs"], has: { ftn: nF / scr > 0.5, personnel: nP / scr > 0.3 }, built: new Date().toISOString(), source: "nflverse play-by-play, FTN charting and participation (CC BY 4.0)" };
}

/* ---------- which filters need which data ---------- */
var NEEDS = { ftn: ["play_action", "screen", "rpo", "motion", "blitz", "blitzers_min", "pass_rushers_min", "pass_rushers_max", "box_min", "box_max", "backfield", "backfield_min"], personnel: ["personnel", "defense_personnel", "defense_db", "formation", "coverage"] };
var FIELD = { play_action: "pa", screen: "scr", rpo: "rpo", motion: "mo", blitz: "blz", blitzers_min: "blz", pass_rushers_min: "rush", pass_rushers_max: "rush", box_min: "box", box_max: "box", backfield: "bk", backfield_min: "bk", personnel: "pers", defense_personnel: "dpers", defense_db: "dpers", formation: "form", coverage: "cov" };
function knownFields(f) { var out = []; Object.keys(f || {}).forEach(function (k) { if (FIELD[k] && f[k] != null && out.indexOf(FIELD[k]) < 0) out.push(FIELD[k]); }); return out; }
function missingData(P, f) {
  var has = P.has || {}, out = [];
  Object.keys(NEEDS).forEach(function (src) { if (!has[src] && NEEDS[src].some(function (k) { return f && f[k] != null; })) out.push(src); });
  return out;
}
var MISSING_MSG = {
  personnel: "Formation, personnel (11, 12, 21 personnel), defensive personnel and man/zone coverage are not in our " + "data for this season: nflverse has not published its participation file yet. Say plainly that this can't be checked yet, and offer a nearby split that is available (shotgun, no-huddle, play action, screens, RPO, motion, number of backs in the backfield, defenders in the box, blitzes), labeled as a proxy.",
  ftn: "Play-action, screen, RPO, motion, blitz, box-count and backfield splits are not in our data yet (FTN charting has not loaded). Say plainly that this can't be checked yet."
};

/* ---------- filters ---------- */
var TYPES = { scrimmage: "RZPX", rush: "RZK", run: "RZK", designed_run: "R", scramble: "Z", pass: "PS", pass_attempt: "PS", sack: "X", dropback: "PXZ", net_pass: "PX", all: "RZPX" };
function norm(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim(); }
function arr(x) { return x == null ? null : Array.isArray(x) ? x : [x]; }

function makePred(f, ctx) {
  f = f || {};
  var kinds = TYPES[String(f.type || "scrimmage").toLowerCase().replace(/ /g, "_")] || TYPES.scrimmage;
  var downs = arr(f.down), qtrs = arr(f.quarter), dirs = arr(f.direction), gaps = arr(f.gap);
  var dset = dirs && dirs.map(function (d) { d = String(d).toLowerCase(); return d[0] === "l" ? "L" : d[0] === "m" || d[0] === "c" ? "M" : d[0] === "r" ? "R" : ""; });
  var gset = gaps && gaps.map(function (g) { g = String(g).toLowerCase(); return g[0] === "e" ? "E" : g[0] === "t" ? "T" : g[0] === "g" ? "G" : ""; });
  var plen = f.pass_length ? String(f.pass_length).toLowerCase()[0] === "d" ? "D" : "S" : null;
  var player = f.player ? norm(f.player) : null, wkFrom = f.week_from || 0, wkTo = f.week_to || 99, lastN = f.last_n_games || 0;
  var wkSet = null;
  if (lastN && ctx && ctx.team && ctx.weeksByTeam && ctx.weeksByTeam[ctx.team]) { var ws = ctx.weeksByTeam[ctx.team]; wkSet = {}; ws.slice(-lastN).forEach(function (w) { wkSet[w] = 1; }); }
  var opp = f.opponent ? String(f.opponent).toUpperCase() : null;
  var known = f._known && f._known.length ? f._known : null;
  var pers = f.personnel != null ? arr(f.personnel).map(function (x) { return String(x).replace(/\D/g, ""); }) : null;
  var dpers = f.defense_personnel != null ? arr(f.defense_personnel).map(function (x) { return String(x).replace(/\s/g, "").replace(/[^0-9-]/g, ""); }) : null;
  var form = f.formation ? String(f.formation).toLowerCase().replace(/_/g, " ") : null, cov = f.coverage ? (/man/i.test(f.coverage) ? "man" : "zone") : null;
  return function (r) {
    if (kinds.indexOf(r[I.kind]) < 0) return false;
    if (r[I.wk] < wkFrom || r[I.wk] > wkTo) return false;
    if (wkSet && !wkSet[r[I.wk]]) return false;
    if (downs && downs.indexOf(r[I.down]) < 0) return false;
    if (f.to_go_min != null && r[I.togo] < f.to_go_min) return false;
    if (f.to_go_max != null && r[I.togo] > f.to_go_max) return false;
    if (qtrs && qtrs.indexOf(r[I.qtr]) < 0) return false;
    if (f.half === 1 && r[I.qtr] > 2) return false;
    if (f.half === 2 && (r[I.qtr] < 3 || r[I.qtr] > 4)) return false;
    if (f.red_zone && r[I.yl] > 20) return false;
    if (f.yardline_100_max != null && r[I.yl] > f.yardline_100_max) return false;
    if (f.yardline_100_min != null && r[I.yl] < f.yardline_100_min) return false;
    if (f.goal_to_go && !(r[I.yl] <= r[I.togo])) return false;
    if (dset && dset.indexOf(r[I.dir]) < 0) return false;
    if (gset && gset.indexOf(r[I.gap]) < 0) return false;
    if (plen && r[I.plen] !== plen) return false;
    if (f.shotgun != null && !!r[I.sg] !== !!f.shotgun) return false;
    if (f.no_huddle != null && !!r[I.nh] !== !!f.no_huddle) return false;
    if (f.score_state) { var s = String(f.score_state)[0].toLowerCase(), d = r[I.sd]; if (s === "l" && !(d > 0)) return false; if (s === "t" && !(d < 0)) return false; if (s === "d" || s === "e" || s === "i") { if (d !== 0) return false; } }
    if (f.min_yards != null && r[I.yds] < f.min_yards) return false;
    if (f.max_yards != null && r[I.yds] > f.max_yards) return false;
    if (f.first_down != null && !!r[I.fd] !== !!f.first_down) return false;
    if (f.touchdown != null && !!r[I.td] !== !!f.touchdown) return false;
    if (f.turnover && !(r[I.int] || r[I.fl])) return false;
    if (opp && r[I.off] !== opp && r[I.def] !== opp) return false;
    if (known) for (var kk = 0; kk < known.length; kk++) { var kv = r[I[known[kk]]]; if (kv == null || kv === "") return false; }
    if (f.play_action != null && r[I.pa] !== (f.play_action ? 1 : 0)) return false;
    if (f.screen != null && r[I.scr] !== (f.screen ? 1 : 0)) return false;
    if (f.rpo != null && r[I.rpo] !== (f.rpo ? 1 : 0)) return false;
    if (f.motion != null && r[I.mo] !== (f.motion ? 1 : 0)) return false;
    if (f.blitz != null) { if (r[I.blz] == null) return false; if ((r[I.blz] >= 1) !== !!f.blitz) return false; }
    if (f.blitzers_min != null && !(r[I.blz] != null && r[I.blz] >= f.blitzers_min)) return false;
    if (f.pass_rushers_min != null && !(r[I.rush] != null && r[I.rush] >= f.pass_rushers_min)) return false;
    if (f.pass_rushers_max != null && !(r[I.rush] != null && r[I.rush] <= f.pass_rushers_max)) return false;
    if (f.box_min != null && !(r[I.box] != null && r[I.box] >= f.box_min)) return false;
    if (f.box_max != null && !(r[I.box] != null && r[I.box] <= f.box_max)) return false;
    if (f.backfield != null && r[I.bk] !== f.backfield) return false;
    if (f.backfield_min != null && !(r[I.bk] != null && r[I.bk] >= f.backfield_min)) return false;
    if (pers && pers.indexOf(r[I.pers]) < 0) return false;
    if (dpers && dpers.indexOf(r[I.dpers]) < 0) return false;
    if (f.defense_db != null && !(r[I.dpers] && +String(r[I.dpers]).split("-")[2] === +f.defense_db)) return false;
    if (form && String(r[I.form] || "").indexOf(form) < 0) return false;
    if (cov && r[I.cov] !== cov) return false;
    if (player && ctx && ctx.names) { var a = ctx.names[r[I.n1]], b = ctx.names[r[I.n2]]; if (!((a && norm(a).indexOf(player) > -1) || (b && norm(b).indexOf(player) > -1))) return false; }
    return true;
  };
}

function blank() { return { plays: 0, yards: 0, fd: 0, td: 0, epa: 0, epaN: 0, suc: 0, sucN: 0, comp: 0, att: 0, air: 0, yac: 0, ints: 0, fum: 0, hits: 0, tfl: 0, games: {} }; }
function add(a, r) {
  a.plays++; a.yards += r[I.yds]; a.fd += r[I.fd]; a.td += r[I.td]; a.games[r[I.wk]] = 1;
  if (r[I.epa] != null) { a.epa += r[I.epa]; a.epaN++; } if (r[I.suc] != null) { a.suc += r[I.suc]; a.sucN++; }
  if (r[I.kind] === "P" || r[I.kind] === "S") { a.att++; a.comp += r[I.comp]; a.ints += r[I.int]; if (r[I.comp]) { a.yac += r[I.yac] || 0; } a.air += r[I.comp] ? (r[I.yds] - (r[I.yac] || 0)) : 0; }
  a.fum += r[I.fl]; a.hits += r[I.hit]; a.tfl += r[I.tfl];
}
function r1(x) { return Math.round(x * 10) / 10; }
function r2(x) { return Math.round(x * 100) / 100; }
function fin(a) {
  var g = a.gp || Object.keys(a.games).length;
  var o = { plays: a.plays, yards: a.yards, yards_per_play: a.plays ? r2(a.yards / a.plays) : null, first_downs: a.fd, touchdowns: a.td, games: g };
  if (a.plays) { o.first_down_rate_pct = r1(a.fd * 100 / a.plays); if (a.sucN) o.success_rate_pct = r1(a.suc * 100 / a.sucN); if (a.epaN) o.epa_per_play = r2(a.epa / a.epaN); }
  if (a.att) { o.completions = a.comp; o.attempts = a.att; o.completion_pct = r1(a.comp * 100 / a.att); o.interceptions = a.ints; }
  if (a.fum) o.fumbles_lost = a.fum; if (a.tfl) o.tackles_for_loss = a.tfl;
  o.plays_per_game = g ? r1(a.plays / g) : null; o.yards_per_game = g ? r1(a.yards / g) : null;
  return o;
}

function prep(P) {
  if (P._ready) return P;
  var weeks = {}, teams = {};
  P.rows.forEach(function (r) { [r[I.off], r[I.def]].forEach(function (t) { teams[t] = 1; (weeks[t] = weeks[t] || {})[r[I.wk]] = 1; }); });
  P.weeksByTeam = {}; Object.keys(weeks).forEach(function (t) { P.weeksByTeam[t] = Object.keys(weeks[t]).map(Number).sort(function (a, b) { return a - b; }); });
  P.teamList = Object.keys(teams).sort();
  P.byOff = {}; P.byDef = {}; P.rows.forEach(function (r) { (P.byOff[r[I.off]] = P.byOff[r[I.off]] || []).push(r); (P.byDef[r[I.def]] = P.byDef[r[I.def]] || []).push(r); });
  P._ready = true; return P;
}

// totals for one team (side) with a filter
function teamAgg(P, team, side, f) {
  var pred = makePred(f, { team: team, weeksByTeam: P.weeksByTeam, names: P.names }), a = blank(), rows = (side === "offense" ? P.byOff : P.byDef)[team] || [];
  for (var i = 0; i < rows.length; i++) { if (pred(rows[i])) add(a, rows[i]); }
  var ws = (P.weeksByTeam[team] || []).filter(function (w) { return w >= (f && f.week_from || 0) && w <= (f && f.week_to || 99); }); if (f && f.last_n_games) ws = ws.slice(-f.last_n_games);
  a.gp = ws.length;
  return a;
}

var MEAS = {
  share_of_yards: function (n, b) { return b.yards > 0 ? n.yards * 100 / b.yards : null; },
  share_of_plays: function (n, b) { return b.plays > 0 ? n.plays * 100 / b.plays : null; },
  yards_per_play: function (n) { return n.plays ? n.yards / n.plays : null; },
  first_down_rate: function (n) { return n.plays ? n.fd * 100 / n.plays : null; },
  success_rate: function (n) { return n.sucN ? n.suc * 100 / n.sucN : null; },
  epa_per_play: function (n) { return n.epaN ? n.epa / n.epaN : null; },
  td_rate: function (n) { return n.plays ? n.td * 100 / n.plays : null; },
  completion_pct: function (n) { return n.att ? n.comp * 100 / n.att : null; },
  yac_share_of_pass_yards: function (n) { var y = n.air + n.yac; return y > 0 ? n.yac * 100 / y : null; },
  td_per_game: function (n) { var g = n.gp || Object.keys(n.games).length; return g ? n.td / g : null; },
  fd_per_game: function (n) { var g = n.gp || Object.keys(n.games).length; return g ? n.fd / g : null; },
  yards_per_game: function (n) { var g = n.gp || Object.keys(n.games).length; return g ? n.yards / g : null; },
  plays_per_game: function (n) { var g = n.gp || Object.keys(n.games).length; return g ? n.plays / g : null; },
  share_of_yards_on_plays: null
};

function resolveTeam(P, t) {
  if (!t) return null; var u = String(t).toUpperCase().trim();
  if (P.teamList.indexOf(u) > -1) return u;
  return null;
}

/* query(P, f): f = { team, side:'defense'|'offense', filter:{...}, base:{...}, measure, rank_all:true }
   Default measure: share_of_yards of filter within base (base defaults to all scrimmage plays of the same type family). */
function query(P, f) {
  prep(P); f = f || {};
  var side = String(f.side || "defense").toLowerCase().indexOf("off") === 0 ? "offense" : "defense";
  var flt = f.filter || {}, base = f.base || {};
  var miss = missingData(P, flt).concat(missingData(P, base)); if (miss.length) return { error: MISSING_MSG[miss[0]], unavailable: true };
  var kn = knownFields(flt); if (f.base && kn.length) base = Object.assign({}, base, { _known: kn.concat(base._known || []) });
  var measure = MEAS[f.measure] ? f.measure : (f.base ? "share_of_yards" : "yards_per_play");
  var teams = P.teamList, rows = [];
  teams.forEach(function (t) {
    var n = teamAgg(P, t, side, flt), b = f.base ? teamAgg(P, t, side, base) : n;
    var v = MEAS[measure](n, b);
    rows.push({ team: t, value: v == null ? null : r1(v), num: n, base: b });
  });
  var ranked = rows.filter(function (r) { return r.value != null; }).sort(function (a, b) { return b.value - a.value; });
  ranked.forEach(function (r, i) { r.rank_high_to_low = i + 1; });
  var out = { measure: measure, side: side, through_week: P.through_week, season: P.season, filter: flt, base: f.base ? base : undefined, teams_ranked: ranked.length };
  var tm = resolveTeam(P, f.team);
  if (f.by && !f.team) return { error: "Give a team to split by half, quarter, score or down." };
  if (f.team && !tm) return { error: "Unknown team '" + String(f.team).slice(0, 20) + "'. Use the team abbreviation (e.g. NYG)." };
  if (tm) {
    var me = rows.filter(function (r) { return r.team === tm; })[0];
    if (!me || me.value == null) return { error: "No plays match that split for " + tm + " this season." };
    out.team = tm; out.value = me.value; out.numerator = fin(me.num); if (f.base) out.base_totals = fin(me.base);
    out.rank_high_to_low = me.rank_high_to_low; out.out_of = ranked.length;
    var pg = ranked.map(function (r) { return r.value; }); out.league_average = r1(pg.reduce(function (a, b) { return a + b; }, 0) / pg.length);
    out.highest = ranked.slice(0, 3).map(function (r) { return { team: r.team, value: r.value }; });
    out.lowest = ranked.slice(-3).reverse().map(function (r) { return { team: r.team, value: r.value }; });
    var unit = measure.indexOf("share") > -1 || /rate|pct/.test(measure) ? "percent" : "number"; out.unit = unit;
    if (f.by) {
      var BY = { half: [["1st half", { half: 1 }], ["2nd half", { half: 2 }]], quarter: [["1st quarter", { quarter: 1 }], ["2nd quarter", { quarter: 2 }], ["3rd quarter", { quarter: 3 }], ["4th quarter", { quarter: 4 }]], score_state: [["leading", { score_state: "leading" }], ["tied", { score_state: "tied" }], ["trailing", { score_state: "trailing" }]], down: [["1st down", { down: 1 }], ["2nd down", { down: 2 }], ["3rd down", { down: 3 }], ["4th down", { down: 4 }]] };
      var grp = BY[String(f.by)]; if (!grp) return { error: "by must be half, quarter, score_state or down." };
      out.by = grp.map(function (g) {
        var n2 = teamAgg(P, tm, side, Object.assign({}, flt, g[1])), b2 = f.base ? teamAgg(P, tm, side, Object.assign({}, base, g[1])) : n2, v2 = MEAS[measure](n2, b2);
        return { group: g[0], value: v2 == null ? null : r1(v2), numerator_plays: n2.plays, numerator_yards: n2.yards, base_plays: b2.plays, base_yards: b2.yards };
      });
      if (out.by.length === 2 && out.by[0].value != null && out.by[1].value != null) out.shift = out.by[0].group + " " + out.by[0].value + " to " + out.by[1].group + " " + out.by[1].value + " (" + (out.by[1].value - out.by[0].value >= 0 ? "+" : "") + r1(out.by[1].value - out.by[0].value) + ")";
    }
    out.note = "Rank 1 = highest value in the league (not necessarily best). Rush yards include QB scrambles. Regular season " + P.season + " through Week " + P.through_week + ", from nflverse play-by-play.";
  } else {
    out.highest = ranked.slice(0, 5).map(function (r) { return { team: r.team, value: r.value, numerator: r.num.yards + " yds / " + r.num.plays + " plays" }; });
    out.lowest = ranked.slice(-5).reverse().map(function (r) { return { team: r.team, value: r.value }; });
    out.note = "Give a team to get its number and rank. Rank 1 = highest value.";
  }
  return out;
}

/* ---------- ready-made team stats ---------- */
function fmtN(x) { return Math.round(x).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
// each spec: id, label, group, explain, measure, filter, base (optional), sides: 'both' | 'def' | 'off'; hbOff / hbDef = higher is better?
var SPECS = [
  // volume (the basics: yards, touchdowns, attempts per game)
  { id: "pass_yds_pg", label: "Passing yards per game", labelDef: "Passing yards allowed per game", group: "Volume", measure: "yards_per_game", filter: { type: "net_pass" }, unit: "pass yards", hbOff: true, hbDef: false, explain: "Net passing yards per game (sack yards taken off), the way the league counts team passing yards. For a defense, the passing yards it allows." },
  { id: "rush_yds_pg", label: "Rushing yards per game", labelDef: "Rushing yards allowed per game", group: "Volume", measure: "yards_per_game", filter: { type: "rush" }, unit: "rush yards", hbOff: true, hbDef: false, explain: "Rushing yards per game, QB scrambles and kneel-downs included, as the league counts them." },
  { id: "total_yds_pg", label: "Total yards per game", labelDef: "Total yards allowed per game", group: "Volume", measure: "yards_per_game", filter: { type: "scrimmage" }, unit: "yards", hbOff: true, hbDef: false, explain: "Net passing plus rushing yards per game." },
  { id: "pass_td_pg", label: "Passing touchdowns per game", labelDef: "Passing touchdowns allowed per game", group: "Volume", measure: "td_per_game", filter: { type: "pass" }, unit: "pass touchdowns", hbOff: true, hbDef: false, explain: "Touchdown passes per game." },
  { id: "rush_td_pg", label: "Rushing touchdowns per game", labelDef: "Rushing touchdowns allowed per game", group: "Volume", measure: "td_per_game", filter: { type: "rush" }, unit: "rush touchdowns", hbOff: true, hbDef: false, explain: "Rushing touchdowns per game (QB runs included)." },
  { id: "first_downs_pg", label: "First downs per game", labelDef: "First downs allowed per game", group: "Volume", measure: "fd_per_game", filter: { type: "scrimmage" }, unit: "first downs", hbOff: true, hbDef: false, explain: "First downs gained on offensive plays per game (penalty first downs not counted)." },
  { id: "pass_att_pg", label: "Pass attempts per game", labelDef: "Pass attempts faced per game", group: "Volume", measure: "plays_per_game", filter: { type: "pass" }, unit: "pass attempts", hbOff: null, hbDef: null, note: "ranked high to low", explain: "Pass attempts per game (sacks not counted). A style stat: high is not good or bad." },
  { id: "rush_att_pg", label: "Rushing attempts per game", labelDef: "Rushing attempts faced per game", group: "Volume", measure: "plays_per_game", filter: { type: "rush" }, unit: "rush attempts", hbOff: null, hbDef: null, note: "ranked high to low", explain: "Rushing attempts per game, scrambles and kneels included. A style stat." },
  { id: "comp_pct", label: "Completion percentage", labelDef: "Completion percentage allowed", group: "Volume", measure: "completion_pct", filter: { type: "pass" }, unit: "passes", hbOff: true, hbDef: false, explain: "Completed passes divided by attempts." },
  { id: "ypa_gross", label: "Yards per pass attempt", labelDef: "Yards per pass attempt allowed", group: "Volume", measure: "yards_per_play", filter: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: false, explain: "Passing yards divided by attempts (sacks not counted)." },
  { id: "ypc_all", label: "Yards per rush", labelDef: "Yards per rush allowed", group: "Volume", measure: "yards_per_play", filter: { type: "rush" }, unit: "rushes", hbOff: true, hbDef: false, explain: "Rushing yards divided by rushing attempts, scrambles and kneels included." },
  { id: "sacks_pg", label: "Sacks taken per game", labelDef: "Sacks per game by the defense", group: "Volume", measure: "plays_per_game", filter: { type: "sack" }, unit: "sacks", hbOff: false, hbDef: true, explain: "Sacks per game. For a defense, sacks it makes." },
  // run game
  { id: "scramble_share_rush_yds", label: "Share of rush yards from QB scrambles", labelDef: "Share of rush yards allowed that came on QB scrambles", group: "Run game", measure: "share_of_yards", filter: { type: "scramble" }, base: { type: "rush" }, unit: "rush yards", hbOff: null, hbDef: false,
    explain: "Of all the rushing yards (designed runs plus QB scrambles), the share that came on QB scrambles. For a defense, the share of the rush yards it allowed that came on scrambles." },
  { id: "scramble_yards_pg", label: "QB scramble yards per game", group: "Run game", measure: "yards_per_game", filter: { type: "scramble" }, unit: "scramble yards", hbOff: true, hbDef: false, explain: "Yards gained on QB scrambles per game (plays where the QB left the pocket on a pass play and ran)." },
  { id: "scramble_rate_dropbacks", label: "Scramble rate on dropbacks", group: "Run game", measure: "share_of_plays", filter: { type: "scramble" }, base: { type: "dropback" }, unit: "dropbacks", hbOff: null, hbDef: false, explain: "Share of dropbacks (passes, sacks and scrambles) that turned into a QB scramble." },
  { id: "scramble_ypa", label: "Yards per scramble", group: "Run game", measure: "yards_per_play", filter: { type: "scramble" }, unit: "scrambles", hbOff: true, hbDef: false, explain: "Average yards gained when the QB scrambles." },
  { id: "scramble_first_down_rate", label: "Scramble first-down rate", group: "Run game", measure: "first_down_rate", filter: { type: "scramble" }, unit: "scrambles", hbOff: true, hbDef: false, explain: "Share of QB scrambles that gain a first down or a touchdown." },
  { id: "designed_run_ypc", label: "Yards per designed run", group: "Run game", measure: "yards_per_play", filter: { type: "designed_run" }, unit: "designed runs", hbOff: true, hbDef: false, explain: "Yards per carry on designed runs only (no QB scrambles)." },
  { id: "run_stuff_rate", label: "Stuffed run rate (0 yards or less)", group: "Run game", measure: "share_of_plays", filter: { type: "designed_run", max_yards: 0 }, base: { type: "designed_run" }, unit: "designed runs", hbOff: false, hbDef: true, explain: "Share of designed runs that gain zero yards or lose yardage." },
  { id: "run_left_share", label: "Share of runs to the left", group: "Run game", measure: "share_of_plays", filter: { type: "designed_run", direction: "left" }, base: { type: "designed_run" }, unit: "designed runs", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of designed runs that go left." },
  { id: "run_middle_share", label: "Share of runs up the middle", group: "Run game", measure: "share_of_plays", filter: { type: "designed_run", direction: "middle" }, base: { type: "designed_run" }, unit: "designed runs", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of designed runs that go up the middle." },
  { id: "run_right_share", label: "Share of runs to the right", group: "Run game", measure: "share_of_plays", filter: { type: "designed_run", direction: "right" }, base: { type: "designed_run" }, unit: "designed runs", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of designed runs that go right." },
  { id: "run_outside_share", label: "Share of runs outside the tackles", group: "Run game", measure: "share_of_plays", filter: { type: "designed_run", gap: "end" }, base: { type: "designed_run" }, unit: "designed runs", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of designed runs aimed at the end (outside the tackle)." },
  { id: "ypc_left", label: "Yards per carry to the left", group: "Run game", measure: "yards_per_play", filter: { type: "designed_run", direction: "left" }, unit: "runs", hbOff: true, hbDef: false, explain: "Yards per designed run to the left." },
  { id: "ypc_middle", label: "Yards per carry up the middle", group: "Run game", measure: "yards_per_play", filter: { type: "designed_run", direction: "middle" }, unit: "runs", hbOff: true, hbDef: false, explain: "Yards per designed run up the middle." },
  { id: "ypc_right", label: "Yards per carry to the right", group: "Run game", measure: "yards_per_play", filter: { type: "designed_run", direction: "right" }, unit: "runs", hbOff: true, hbDef: false, explain: "Yards per designed run to the right." },
  { id: "ypc_outside", label: "Yards per carry outside the tackles", group: "Run game", measure: "yards_per_play", filter: { type: "designed_run", gap: "end" }, unit: "runs", hbOff: true, hbDef: false, explain: "Yards per designed run aimed at the end." },
  { id: "rush_yds_from_explosive", label: "Share of rush yards from 10+ yard runs", group: "Run game", measure: "share_of_yards", filter: { type: "rush", min_yards: 10 }, base: { type: "rush" }, unit: "rush yards", hbOff: true, hbDef: false, explain: "Share of rushing yards that came on single runs of 10 or more yards." },
  { id: "rush_yds_first_down", label: "Rush yards per game on 1st down", group: "Run game", measure: "yards_per_game", filter: { type: "rush", down: 1 }, unit: "rush yards", hbOff: true, hbDef: false, explain: "Rushing yards (including scrambles) on first down per game." },
  { id: "rush_share_1st_down", label: "Share of rush yards on 1st down", group: "Run game", measure: "share_of_yards", filter: { type: "rush", down: 1 }, base: { type: "rush" }, unit: "rush yards", hbOff: null, hbDef: null, note: "ranked high to low", explain: "Share of rush yards gained on first down." },
  { id: "rush_shotgun_share", label: "Share of runs from shotgun", group: "Run game", measure: "share_of_plays", filter: { type: "designed_run", shotgun: true }, base: { type: "designed_run" }, unit: "designed runs", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of designed runs taken from shotgun or pistol-type formations (nflverse shotgun flag)." },
  // pass game
  { id: "yac_share_pass_yds", label: "Share of pass yards after the catch", group: "Pass game", measure: "yac_share_of_pass_yards", filter: { type: "pass" }, unit: "completion yards", hbOff: true, hbDef: false, explain: "Of the yards on completed passes, the share gained after the catch rather than in the air." },
  { id: "deep_pass_share", label: "Deep pass rate", group: "Pass game", measure: "share_of_plays", filter: { type: "pass", pass_length: "deep" }, base: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of pass attempts thrown deep (about 16+ air yards)." },
  { id: "deep_pass_comp", label: "Deep pass completion rate", group: "Pass game", measure: "completion_pct", filter: { type: "pass", pass_length: "deep" }, unit: "deep attempts", hbOff: true, hbDef: false, explain: "Completion rate on deep passes." },
  { id: "deep_pass_yds_share", label: "Share of pass yards on deep passes", group: "Pass game", measure: "share_of_yards", filter: { type: "pass", pass_length: "deep" }, base: { type: "pass" }, unit: "pass yards", hbOff: true, hbDef: false, explain: "Share of passing yards that came on deep throws." },
  { id: "pass_left_share", label: "Share of passes to the left", group: "Pass game", measure: "share_of_plays", filter: { type: "pass", direction: "left" }, base: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of pass attempts thrown to the left side." },
  { id: "pass_middle_share", label: "Share of passes over the middle", group: "Pass game", measure: "share_of_plays", filter: { type: "pass", direction: "middle" }, base: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of pass attempts thrown over the middle." },
  { id: "pass_right_share", label: "Share of passes to the right", group: "Pass game", measure: "share_of_plays", filter: { type: "pass", direction: "right" }, base: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of pass attempts thrown to the right side." },
  { id: "pass_ypa_middle", label: "Yards per pass over the middle", group: "Pass game", measure: "yards_per_play", filter: { type: "pass", direction: "middle" }, unit: "attempts", hbOff: true, hbDef: false, explain: "Yards per attempt on passes thrown over the middle." },
  { id: "pass_ypa_left", label: "Yards per pass to the left", group: "Pass game", measure: "yards_per_play", filter: { type: "pass", direction: "left" }, unit: "attempts", hbOff: true, hbDef: false, explain: "Yards per attempt on passes thrown to the left." },
  { id: "pass_ypa_right", label: "Yards per pass to the right", group: "Pass game", measure: "yards_per_play", filter: { type: "pass", direction: "right" }, unit: "attempts", hbOff: true, hbDef: false, explain: "Yards per attempt on passes thrown to the right." },
  { id: "pass_explosive_share", label: "Share of pass yards from 20+ yard completions", group: "Pass game", measure: "share_of_yards", filter: { type: "pass", min_yards: 20 }, base: { type: "pass" }, unit: "pass yards", hbOff: true, hbDef: false, explain: "Share of passing yards that came on single completions of 20 or more yards." },
  { id: "sack_yards_pg", label: "Sack yards lost per game", labelDef: "Sack yards per game forced by the defense", group: "Pass game", measure: "yards_per_game", filter: { type: "sack" }, unit: "yards", hbOff: false, hbDef: true, neg: true, explain: "Yards lost on sacks per game (shown as a positive number of yards lost)." },
  { id: "pass_net_ypa", label: "Net yards per dropback", group: "Pass game", measure: "yards_per_play", filter: { type: "net_pass" }, unit: "dropbacks", hbOff: true, hbDef: false, explain: "Passing yards minus sack yards, per pass attempt plus sack." },
  { id: "pass_shotgun_share", label: "Share of passes from shotgun", group: "Pass game", measure: "share_of_plays", filter: { type: "pass", shotgun: true }, base: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of pass attempts thrown from shotgun." },
  { id: "no_huddle_rate", label: "No-huddle rate", group: "Pass game", measure: "share_of_plays", filter: { type: "scrimmage", no_huddle: true }, base: { type: "scrimmage" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays run without a huddle." },
  // situational splits
  { id: "third_short_conv", label: "Third-and-short conversion rate (1-3 yards)", group: "Situational splits", measure: "first_down_rate", filter: { type: "scrimmage", down: 3, to_go_max: 3 }, unit: "third downs", hbOff: true, hbDef: false, explain: "Share of third-and-1-to-3 plays that get a first down or touchdown." },
  { id: "third_medium_conv", label: "Third-and-medium conversion rate (4-6 yards)", group: "Situational splits", measure: "first_down_rate", filter: { type: "scrimmage", down: 3, to_go_min: 4, to_go_max: 6 }, unit: "third downs", hbOff: true, hbDef: false, explain: "Share of third-and-4-to-6 plays that get a first down or touchdown." },
  { id: "third_long_conv", label: "Third-and-long conversion rate (7+ yards)", group: "Situational splits", measure: "first_down_rate", filter: { type: "scrimmage", down: 3, to_go_min: 7 }, unit: "third downs", hbOff: true, hbDef: false, explain: "Share of third-and-7-or-more plays that get a first down or touchdown." },
  { id: "third_long_rate", label: "Share of third downs that are 7+ to go", group: "Situational splits", measure: "share_of_plays", filter: { type: "scrimmage", down: 3, to_go_min: 7 }, base: { type: "scrimmage", down: 3 }, unit: "third downs", hbOff: false, hbDef: true, explain: "Share of third downs that start with 7 or more yards to go." },
  { id: "first_down_pass_rate", label: "First-down pass rate", group: "Situational splits", measure: "share_of_plays", filter: { type: "net_pass", down: 1 }, base: { type: "scrimmage", down: 1 }, unit: "first-down plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of first-down plays that are passes or sacks (scrambles count as runs here)." },
  { id: "first_down_ypp", label: "Yards per play on 1st down", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", down: 1 }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play on first down." },
  { id: "second_long_ypp", label: "Yards per play on 2nd-and-long (7+)", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", down: 2, to_go_min: 7 }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play on second-and-7-or-more." },
  { id: "pass_rate_trailing", label: "Pass rate when trailing", group: "Situational splits", measure: "share_of_plays", filter: { type: "net_pass", score_state: "trailing" }, base: { type: "scrimmage", score_state: "trailing" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays that are passes or sacks while behind on the scoreboard." },
  { id: "pass_rate_leading", label: "Pass rate when leading", group: "Situational splits", measure: "share_of_plays", filter: { type: "net_pass", score_state: "leading" }, base: { type: "scrimmage", score_state: "leading" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays that are passes or sacks while ahead on the scoreboard." },
  { id: "ypp_leading", label: "Yards per play when leading", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", score_state: "leading" }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play while ahead." },
  { id: "ypp_trailing", label: "Yards per play when trailing", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", score_state: "trailing" }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play while behind." },
  { id: "ypp_4th_quarter", label: "Yards per play in the 4th quarter", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", quarter: 4 }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play in the fourth quarter." },
  { id: "ypp_1st_quarter", label: "Yards per play in the 1st quarter", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", quarter: 1 }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play in the first quarter." },
  { id: "epa_4th_quarter", label: "EPA per play in the 4th quarter", group: "Situational splits", measure: "epa_per_play", filter: { type: "scrimmage", quarter: 4 }, unit: "plays", fmt: "epa", hbOff: true, hbDef: false, explain: "Expected points added per play in the fourth quarter." },
  { id: "rz_run_rate", label: "Red zone run rate", group: "Situational splits", measure: "share_of_plays", filter: { type: "rush", red_zone: true }, base: { type: "scrimmage", red_zone: true }, unit: "red zone plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays inside the opponent's 20 that are runs (including scrambles)." },
  { id: "rz_ypp", label: "Red zone yards per play", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", red_zone: true }, unit: "red zone plays", hbOff: true, hbDef: false, explain: "Average yards per play inside the 20." },
  { id: "goal_to_go_run_rate", label: "Goal-to-go run rate", group: "Situational splits", measure: "share_of_plays", filter: { type: "rush", goal_to_go: true }, base: { type: "scrimmage", goal_to_go: true }, unit: "goal-to-go plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of goal-to-go plays that are runs." },
  { id: "shotgun_rate", label: "Shotgun rate", group: "Situational splits", measure: "share_of_plays", filter: { type: "scrimmage", shotgun: true }, base: { type: "scrimmage" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays run out of shotgun." },
  { id: "shotgun_ypp", label: "Yards per play from shotgun", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", shotgun: true }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play from shotgun." },
  { id: "under_center_ypp", label: "Yards per play from under center", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", shotgun: false }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play from under center." },
  { id: "explosive_yards_share", label: "Share of yards from 20+ yard plays", group: "Situational splits", measure: "share_of_yards", filter: { type: "scrimmage", min_yards: 20 }, base: { type: "scrimmage" }, unit: "yards", hbOff: true, hbDef: false, explain: "Share of all yards (net) that came on single plays of 20 or more yards." },
  // charted by FTN (play action, screens, RPO, motion, blitzes, box count, backs)
  { id: "play_action_rate", needs: "ftn", label: "Play-action rate", group: "Pass game", measure: "share_of_plays", filter: { type: "pass", play_action: true }, base: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of pass attempts that use a play-action fake (FTN charting)." },
  { id: "play_action_ypa", needs: "ftn", label: "Yards per play-action pass", group: "Pass game", measure: "yards_per_play", filter: { type: "pass", play_action: true }, unit: "play-action passes", hbOff: true, hbDef: false, explain: "Yards per attempt on play-action passes." },
  { id: "screen_rate", needs: "ftn", label: "Screen pass rate", group: "Pass game", measure: "share_of_plays", filter: { type: "pass", screen: true }, base: { type: "pass" }, unit: "pass attempts", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of pass attempts that are screens (FTN charting)." },
  { id: "rpo_rate", needs: "ftn", label: "RPO rate", group: "Situational splits", measure: "share_of_plays", filter: { type: "scrimmage", rpo: true }, base: { type: "scrimmage" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays that are run-pass options (FTN charting)." },
  { id: "motion_rate", needs: "ftn", label: "Pre-snap motion rate", group: "Situational splits", measure: "share_of_plays", filter: { type: "scrimmage", motion: true }, base: { type: "scrimmage" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays with a player in motion before the snap (FTN charting)." },
  { id: "motion_ypp", needs: "ftn", label: "Yards per play with motion", group: "Situational splits", measure: "yards_per_play", filter: { type: "scrimmage", motion: true }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play when there is pre-snap motion." },
  { id: "blitz_rate", needs: "ftn", label: "Blitz rate (5+ rushers)", group: "Pass rush", measure: "share_of_plays", filter: { type: "net_pass", blitz: true }, base: { type: "net_pass" }, unit: "dropbacks", hbOff: null, hbDef: null, note: "ranked high to low", explain: "Share of dropbacks where the defense sends extra pass rushers (FTN charting). Offense: how often it is blitzed." },
  { id: "blitz_epa", needs: "ftn", label: "EPA per dropback against the blitz", group: "Pass rush", measure: "epa_per_play", filter: { type: "net_pass", blitz: true }, unit: "dropbacks", fmt: "epa", hbOff: true, hbDef: false, explain: "Expected points added per dropback when the defense blitzes." },
  { id: "blitz_ypa", needs: "ftn", label: "Net yards per dropback against the blitz", group: "Pass rush", measure: "yards_per_play", filter: { type: "net_pass", blitz: true }, unit: "dropbacks", hbOff: true, hbDef: false, explain: "Yards per dropback (sacks included) against a blitz." },
  { id: "heavy_box_rate", needs: "ftn", label: "Runs against 8+ defenders in the box", group: "Run game", measure: "share_of_plays", filter: { type: "rush", box_min: 8 }, base: { type: "rush", box_min: 1 }, unit: "runs", hbOff: false, hbDef: null, note: "ranked high to low", explain: "Share of runs (that were charted) that face eight or more defenders in the box." },
  { id: "ypc_heavy_box", needs: "ftn", label: "Yards per carry against 8+ in the box", group: "Run game", measure: "yards_per_play", filter: { type: "designed_run", box_min: 8 }, unit: "runs", hbOff: true, hbDef: false, explain: "Yards per designed run when the defense has eight or more in the box." },
  { id: "ypc_light_box", needs: "ftn", label: "Yards per carry against 6 or fewer in the box", group: "Run game", measure: "yards_per_play", filter: { type: "designed_run", box_max: 6 }, unit: "runs", hbOff: true, hbDef: false, explain: "Yards per designed run when the defense has six or fewer in the box." },
  { id: "two_back_rate", needs: "ftn", label: "Plays with 2+ backs in the backfield", group: "Situational splits", measure: "share_of_plays", filter: { type: "scrimmage", backfield_min: 2 }, base: { type: "scrimmage", backfield_min: 1 }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays with two or more running backs or fullbacks in the backfield (FTN charting)." },
  // personnel (only when nflverse has published its participation data for the season)
  { id: "pers_11_rate", needs: "personnel", label: "11 personnel rate (1 RB, 1 TE, 3 WR)", group: "Personnel", measure: "share_of_plays", filter: { type: "scrimmage", personnel: "11" }, base: { type: "scrimmage" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays with one running back, one tight end and three receivers." },
  { id: "pers_12_rate", needs: "personnel", label: "12 personnel rate (1 RB, 2 TE, 2 WR)", group: "Personnel", measure: "share_of_plays", filter: { type: "scrimmage", personnel: "12" }, base: { type: "scrimmage" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays with one running back, two tight ends and two receivers." },
  { id: "pers_21_rate", needs: "personnel", label: "21 personnel rate (2 RB, 1 TE, 2 WR)", group: "Personnel", measure: "share_of_plays", filter: { type: "scrimmage", personnel: "21" }, base: { type: "scrimmage" }, unit: "plays", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Share of plays with two running backs, one tight end and two receivers." },
  { id: "pers_11_ypp", needs: "personnel", label: "Yards per play from 11 personnel", group: "Personnel", measure: "yards_per_play", filter: { type: "scrimmage", personnel: "11" }, unit: "plays", hbOff: true, hbDef: false, explain: "Average yards per play out of 11 personnel." },
  { id: "pers_11_epa", needs: "personnel", label: "EPA per play from 11 personnel", group: "Personnel", measure: "epa_per_play", filter: { type: "scrimmage", personnel: "11" }, unit: "plays", fmt: "epa", hbOff: true, hbDef: false, explain: "Expected points added per play out of 11 personnel." },
  { id: "pass_share_of_yards", label: "Share of yards through the air", group: "Situational splits", measure: "share_of_yards", filter: { type: "net_pass" }, base: { type: "scrimmage" }, unit: "yards", hbOff: true, hbDef: null, note: "ranked high to low", explain: "Net passing yards (passes minus sacks) as a share of total yards from scrimmage (rush yards include scrambles)." }
];

function metrics(P) {
  prep(P);
  var out = {}, gp = {};
  P.teamList.forEach(function (t) { gp[t] = (P.weeksByTeam[t] || []).length; });
  SPECS.forEach(function (s) {
    if (s.needs && !(P.has && P.has[s.needs])) return;
    var kn = knownFields(s.filter), sbase = s.base && kn.length ? Object.assign({}, s.base, { _known: kn }) : s.base;
    ["off", "def"].forEach(function (sd) {
      var hb = sd === "off" ? s.hbOff : s.hbDef;
      if (hb === undefined) return;
      var side = sd === "off" ? "offense" : "defense";
      var vals = {}, det = {}, nums = {};
      P.teamList.forEach(function (t) {
        var n = teamAgg(P, t, side, s.filter), b = s.base ? teamAgg(P, t, side, sbase) : n;
        var v = MEAS[s.measure](n, b); if (v == null) return;
        if (s.neg) v = Math.abs(v);
        vals[t] = (s.fmt === "epa") ? Math.round(v * 1000) / 1000 : (s.measure.indexOf("share") > -1 || /rate|pct/.test(s.measure)) ? r1(v) : r2(v);
        var g = n.gp || Object.keys(n.games).length, ms = s.measure;
        det[t] = ms === "share_of_yards" ? fmtN(Math.abs(n.yards)) + " of " + fmtN(Math.abs(b.yards)) + " yards"
          : ms === "share_of_plays" ? fmtN(n.plays) + " of " + fmtN(b.plays) + " " + s.unit
          : ms === "yards_per_play" ? fmtN(n.yards) + " yards on " + fmtN(n.plays) + " " + s.unit
          : ms === "yards_per_game" ? fmtN(Math.abs(n.yards)) + " yards in " + g + " games"
          : ms === "first_down_rate" ? fmtN(n.fd) + " of " + fmtN(n.plays) + " " + s.unit
          : ms === "completion_pct" ? fmtN(n.comp) + " of " + fmtN(n.att) + " passes"
          : ms === "yac_share_of_pass_yards" ? fmtN(n.yac) + " of " + fmtN(n.yac + n.air) + " yards"
          : fmtN(n.plays) + " " + s.unit;
      });
      var hbEff = hb === null ? true : hb;
      var order = Object.keys(vals).sort(function (a, b) { return hbEff ? vals[b] - vals[a] : vals[a] - vals[b]; });
      var ranks = {}, last = null, lastRank = 0;
      order.forEach(function (t, i) { if (last !== null && vals[t] === last) ranks[t] = lastRank; else { ranks[t] = i + 1; lastRank = i + 1; last = vals[t]; } });
      var label = s.label, expl = s.explain;
      if (sd === "def") {
        label = s.labelDef || (s.label + (s.hbDef === null ? " (opponents vs this defense)" : " (allowed)"));
        expl = "Defense version: " + s.explain.charAt(0).toLowerCase() + s.explain.slice(1) + " Measured on what opponents did against this defense.";
      }
      var m = { label: label, group: s.group, hb: hbEff, fmt: s.fmt || (s.measure === "yards_per_play" || s.measure === "yards_per_game" || s.measure === "epa_per_play" ? "num" : "pct"), explain: expl, note: s.note || (hb === null ? "ranked high to low" : null), values: vals, ranks: ranks, detail: det };
      if (s.fmt === "epa") m.fmt = "epa";
      out[s.id + "_" + sd] = m;
    });
  });
  return { metrics: out, games_played: gp };
}

/* A line that talks about personnel, formations or coverage when that data is missing: a plain notice for the host. */
var PERS_TALK = /\b(\d{2}|eleven|twelve|twenty[- ]one|ten|thirteen)\s+personnel\b|\bpersonnel\b|\bformations?\b|\b(?:man|zone) coverage\b|\bcover[- ]?(?:0|1|2|3|4|6)\b|\bquarters coverage\b|\bnickel\b|\bdime\b|\bheavy sets?\b|\bjumbo\b/i;
function unavailableNotice(P, line) {
  if (!P || !PERS_TALK.test(String(line || ""))) return "";
  if (P.has && P.has.personnel) return "";
  return "Can't check this one yet: personnel groupings, formations and man/zone coverage aren't in the " + (P.season || "current") + " data (nflverse hasn't published them). Closest things we can check: shotgun rate, no-huddle, play action, screens, RPO, motion, number of backs, defenders in the box, blitzes. Try saying the team and one of those.";
}

/* ---- week-by-week league rank (the "went from 11th to 4th" graphic) ---- */
var TRAJ_EXTRA = { // stats the snapshot supplies but the plays can also rebuild week by week
  epa: { label: "EPA per play", measure: "epa_per_play", filter: { type: "scrimmage" }, hbOff: true, hbDef: false, fmt: "epa" },
  pass_epa: { label: "Pass EPA per play", measure: "epa_per_play", filter: { type: "dropback" }, hbOff: true, hbDef: false, fmt: "epa" },
  rush_epa: { label: "Rush EPA per play", measure: "epa_per_play", filter: { type: "rush" }, hbOff: true, hbDef: false, fmt: "epa" },
  ypp: { label: "Yards per play", measure: "yards_per_play", filter: { type: "scrimmage" }, hbOff: true, hbDef: false },
  success: { label: "Success rate", measure: "success_rate", filter: { type: "scrimmage" }, hbOff: true, hbDef: false }
};
function trajectoryKey(id) { // "pass_yds_pg_off" -> {spec, side}
  var m = /^(.*)_(off|def)$/.exec(String(id || "")); if (!m) return null; var sd = m[2], base = m[1], s = TRAJ_EXTRA[base] ? Object.assign({ id: base }, TRAJ_EXTRA[base]) : SPECS.filter(function (x) { return x.id === base; })[0];
  if (!s) return null; var hb = sd === "off" ? s.hbOff : s.hbDef; if (hb === undefined) return null; return { spec: s, sd: sd, hb: hb };
}
function trajectory(P, id) {
  prep(P); var k = trajectoryKey(id); if (!k) return null; var s = k.spec; if (s.needs && !(P.has && P.has[s.needs])) return null;
  P._traj = P._traj || {}; if (P._traj[id]) return P._traj[id];
  var side = k.sd === "off" ? "offense" : "defense", kn = knownFields(s.filter), sbase = s.base && kn.length ? Object.assign({}, s.base, { _known: kn }) : s.base, weeks = [], ranks = {}, vals = {}, hbEff = k.hb === null ? true : k.hb;
  P.teamList.forEach(function (t) { ranks[t] = []; vals[t] = []; });
  for (var w = 1; w <= (P.through_week || 0); w++) {
    var cur = {}; weeks.push(w);
    P.teamList.forEach(function (t) {
      var n = teamAgg(P, t, side, Object.assign({}, s.filter, { week_to: w })), b = s.base ? teamAgg(P, t, side, Object.assign({}, sbase, { week_to: w })) : n, v = MEAS[s.measure](n, b);
      if (v != null && s.neg) v = Math.abs(v); cur[t] = v;
    });
    var order = Object.keys(cur).filter(function (t) { return cur[t] != null; }).sort(function (a, b) { return hbEff ? cur[b] - cur[a] : cur[a] - cur[b]; }), rk = {}, last = null, lr = 0;
    order.forEach(function (t, i) { if (last !== null && cur[t] === last) rk[t] = lr; else { rk[t] = i + 1; lr = i + 1; last = cur[t]; } });
    P.teamList.forEach(function (t) { ranks[t].push(rk[t] == null ? null : rk[t]); vals[t].push(cur[t] == null ? null : (s.fmt === "epa" ? Math.round(cur[t] * 1000) / 1000 : Math.round(cur[t] * 10) / 10)); });
  }
  var label = s.label + (k.sd === "def" && s.labelDef ? "" : ""), o = { id: id, label: k.sd === "def" ? (s.labelDef || s.label + " (allowed)") : s.label, side: k.sd, tendency: k.hb === null, weeks: weeks, ranks: ranks, values: vals, teams: P.teamList.length };
  P._traj[id] = o; return o;
}


/* ---------- across seasons: history(load, f) ----------
   load(season) -> compact play table for that season (or null). f = {
     seasons: [2018, 2019, ...], team, side: 'offense'|'defense', player_id, player_name, role: 'passer'|'rusher'|'receiver',
     filter: {...same filters as query...}, base: {...}, measure, min_plays }
   Returns the value, the play count behind it, a season-by-season line, the league average and a rank (teams or players). */
var HMEAS = Object.assign({}, MEAS, {
  total_plays: function (n) { return n.plays; }, total_yards: function (n) { return n.yards; }, total_touchdowns: function (n) { return n.td; },
  total_first_downs: function (n) { return n.fd; }, interception_rate: function (n) { return n.att ? n.ints * 100 / n.att : null; },
  turnover_rate: function (n) { return n.plays ? (n.ints + n.fum) * 100 / n.plays : null; }
});
var HUNIT = { epa_per_play: "EPA per play", success_rate: "%", first_down_rate: "%", td_rate: "%", completion_pct: "%", share_of_plays: "%", share_of_yards: "%", yac_share_of_pass_yards: "%", interception_rate: "%", turnover_rate: "%", yards_per_play: "yards per play", yards_per_game: "yards per game", plays_per_game: "plays per game", td_per_game: "touchdowns per game", fd_per_game: "first downs per game", total_plays: "plays", total_yards: "yards", total_touchdowns: "touchdowns", total_first_downs: "first downs" };
var LOWER_BETTER = { interception_rate: 1, turnover_rate: 1 };
function merge(a, b) { ["plays", "yards", "fd", "td", "epa", "epaN", "suc", "sucN", "comp", "att", "air", "yac", "ints", "fum", "hits", "tfl"].forEach(function (k) { a[k] += b[k]; }); a.gp = (a.gp || 0) + (b.gp || Object.keys(b.games).length); return a; }
function idIndex(P) { // id string -> name index lookups for one season
  if (P._ids) return P._ids; var ids = {}, nameOf = {};
  P.rows.forEach(function (r) { [[I.id1, I.n1], [I.id2, I.n2]].forEach(function (c) { var i = r[c[0]]; if (i != null && i >= 0) { var id = P.names[i]; ids[id] = i; if (r[c[1]] >= 0) nameOf[id] = P.names[r[c[1]]]; } }); });
  P._ids = { ids: ids, nameOf: nameOf }; return P._ids;
}
function addRole(a, r, role) { // like add(), with the yards, touchdowns and EPA credited the official way for this player's role
  add(a, r);
  if (role === "receiver") { a.yards += (r[I.cyd] || 0) - r[I.yds]; if (r[I.td] && r[I.tdp] !== r[I.id2]) a.td--; }
  else if (role === "rusher") { if (r[I.td] && r[I.tdp] != null && r[I.tdp] >= 0 && r[I.tdp] !== r[I.id1]) a.td--; }
  else if (role === "passer" && r[I.qepa] != null && r[I.epa] != null) { a.epa += r[I.qepa] - r[I.epa]; }
}
function roleMatch(r, role, idx) { if (idx == null) return false; if (role === "receiver") return r[I.id2] === idx; if (role === "passer") return r[I.id1] === idx && (r[I.kind] === "P" || r[I.kind] === "X" || r[I.kind] === "Z" || r[I.kind] === "S"); if (role === "rusher") return r[I.id1] === idx && r[I.kind] !== "P" && r[I.kind] !== "X"; return r[I.id1] === idx || r[I.id2] === idx; }
function parseSeasons(x, first, last) {
  var out = [], s = x == null ? "" : x;
  if (Array.isArray(s)) out = s.map(Number);
  else { s = String(s).toLowerCase().trim(); var m;
    if (!s || /^(this|current)/.test(s)) out = [last];
    else if (/^(all|career|every)/.test(s)) { for (var y = first; y <= last; y++) out.push(y); }
    else if ((m = /^last\s*(\d+)/.exec(s))) { for (var y2 = last - (+m[1]) + 1; y2 <= last; y2++) out.push(y2); }
    else if ((m = /^since\s*(\d{4})/.exec(s))) { for (var y3 = +m[1]; y3 <= last; y3++) out.push(y3); }
    else if ((m = /^(\d{4})\s*(?:-|to|through|–)\s*(\d{4})$/.exec(s))) { for (var y4 = +m[1]; y4 <= +m[2]; y4++) out.push(y4); }
    else s.split(/[ ,]+/).forEach(function (t) { if (/^\d{4}$/.test(t)) out.push(+t); });
  }
  var asked = out.slice(); out = out.filter(function (y, i) { return y >= first && y <= last && out.indexOf(y) === i; }).sort();
  return { seasons: out, outside: asked.filter(function (y) { return y < first || y > last; }) };
}
function history(load, f) {
  f = f || {}; var first = f.first_season || 2016, last = f.last_season || 2026;
  var ps = parseSeasons(f.seasons, first, last); if (!ps.seasons.length) return { error: "No play-by-play for those seasons. The data covers " + first + " to " + last + " (regular season).", unavailable: true };
  var flt = f.filter || {}, base = f.base || null, side = String(f.side || "offense").toLowerCase().indexOf("def") === 0 ? "defense" : "offense";
  var measure = HMEAS[f.measure] ? f.measure : (base ? "share_of_plays" : "epa_per_play");
  var notes = [], used = [], skipped = [];
  ps.seasons.forEach(function (y) { var P = load(y); if (!P) { skipped.push(y + " (not loaded)"); return; } prep(P); var miss = missingData(P, flt).concat(base ? missingData(P, base) : []); if (miss.length) { skipped.push(y + " (" + (miss[0] === "ftn" ? "no FTN charting" : "no participation data") + ")"); return; } used.push({ y: y, P: P }); });
  if (!used.length) return { error: "None of those seasons have the data this split needs. " + (skipped.length ? "Skipped: " + skipped.join(", ") + ". " : "") + "Play-action, screen, RPO, motion, blitz and box counts start in 2022; personnel, formation and man/zone coverage cover 2016 to 2025.", unavailable: true };
  if (skipped.length) notes.push("Left out " + skipped.join(", ") + ".");
  if (ps.outside.length) notes.push("No play-by-play for " + ps.outside.join(", ") + " (the data covers " + first + " to " + last + ").");
  var subj = f.player_id || f.player_name ? "player" : f.team ? "team" : "league", role = f.role || "any";
  function val(n, b) { var v = HMEAS[measure](n, b || n); return v == null ? null : v; }
  // the subject, season by season
  var tot = blank(), totB = blank(), seasons = [], pName = f.player_name || "", hitAny = false;
  used.forEach(function (u) {
    var P = u.P, n = blank(), b = blank(), pred = makePred(flt, {}), predB = base ? makePred(base, {}) : null;
    if (subj === "team") { n = teamAgg(P, f.team, side, flt); if (base) b = teamAgg(P, f.team, side, base); }
    else if (subj === "player") {
      var ix = idIndex(P), idx = f.player_id ? ix.ids[f.player_id] : null; if (idx == null) { seasons.push({ season: u.y, plays: 0 }); return; }
      hitAny = true; if (ix.nameOf[f.player_id]) pName = pName || ix.nameOf[f.player_id];
      var wk = {}, wkB = {};
      P.rows.forEach(function (r) { if (r[I.lid] === idx && r[I.lid] >= 0 && !roleMatch(r, role, idx) && ((role === "receiver" && r[I.kind] === "P") || (role === "rusher" && r[I.kind] !== "P" && r[I.kind] !== "X")) && pred(r)) { n.yards += r[I.lyd] || 0; if (r[I.td] && r[I.tdp] === idx) n.td++; return; } if (!roleMatch(r, role, idx)) return; if (f.team && r[I.off] !== f.team && r[I.def] !== f.team) return; if (pred(r)) { addRole(n, r, role); } if (predB && predB(r)) addRole(b, r, role); });
    } else { P.rows.forEach(function (r) { if (pred(r)) add(n, r); if (predB && predB(r)) add(b, r); }); n.gp = P.teamList.length ? Object.keys(n.games).length * P.teamList.length / 2 : 0; }
    var v = val(n, b); seasons.push({ season: u.y, value: v == null ? null : rnd(v, measure), plays: n.plays, base_plays: base ? b.plays : undefined });
    merge(tot, n); if (base) merge(totB, b);
  });
  if (subj === "player" && !hitAny) return { error: "No plays found for " + (f.player_name || "that player") + " as a " + (role === "any" ? "passer, rusher or receiver" : role) + " in " + used.map(function (u) { return u.y; }).join(", ") + ".", unavailable: true };
  var value = val(tot, base ? totB : tot);
  var out = { subject: subj === "team" ? f.team + " " + side : subj === "player" ? (pName || f.player_name) + (role !== "any" ? " (as " + role + ")" : "") : "NFL (all teams)", measure: measure, unit: HUNIT[measure] || "", value: value == null ? null : rnd(value, measure),
    plays: tot.plays, base_plays: base ? totB.plays : undefined, games: tot.gp || undefined, seasons_used: used.map(function (u) { return u.y; }), by_season: seasons.filter(function (x) { return x.plays; }), filter: flt, base: base || undefined, regular_season_only: true };
  if (measure !== "total_plays" && tot.plays && tot.plays < 30) notes.push("Small sample: only " + tot.plays + " plays.");
  // league average over the same seasons and filter (offense plays of every team)
  if (f.no_rank) { if (notes.length) out.notes = notes; return out; }
  if (subj !== "league" && !/^total_|_per_game$/.test(measure)) {
    var L = blank(), LB = blank(); used.forEach(function (u) { var pred = makePred(flt, {}), predB = base ? makePred(base, {}) : null; u.P.rows.forEach(function (r) { if (subj === "player" && role === "passer" && !(r[I.kind] === "P" || r[I.kind] === "X" || r[I.kind] === "Z")) return; if (pred(r)) add(L, r); if (predB && predB(r)) add(LB, r); }); });
    var lv = val(L, base ? LB : L); if (lv != null) out.league_average = rnd(lv, measure);
  }
  // rank
  if (subj === "team") {
    var tv = {}; used.forEach(function (u) { u.P.teamList.forEach(function (t) { var n = teamAgg(u.P, t, side, flt), b = base ? teamAgg(u.P, t, side, base) : null; tv[t] = tv[t] ? { n: merge(tv[t].n, n), b: b ? merge(tv[t].b, b) : null } : { n: merge(blank(), n), b: b ? merge(blank(), b) : null }; }); });
    var hb = side === "offense" ? !LOWER_BETTER[measure] : !!LOWER_BETTER[measure];
    if (/share_of|plays_per_game|total_plays/.test(measure)) hb = null;
    var arr2 = Object.keys(tv).map(function (t) { return { t: t, v: val(tv[t].n, tv[t].b || tv[t].n) }; }).filter(function (x) { return x.v != null; }).sort(function (a, b) { return (hb === false ? 1 : -1) * (b.v - a.v) * (hb === false ? -1 : 1); });
    arr2.sort(function (a, b) { return hb === false ? a.v - b.v : b.v - a.v; });
    var rk = arr2.map(function (x) { return x.t; }).indexOf(f.team); if (rk > -1) { out.rank = rk + 1; out.of = arr2.length; out.rank_note = hb === null ? "ranked high to low (a tendency, not better or worse)" : hb ? "1st is the highest" : "1st is the lowest"; }
    if (side === "defense") out.note_side = "Defense: what opponents did against this team.";
  } else if (subj === "player") {
    var minP = f.min_plays || Math.max(25, Math.round(tot.plays * 0.25)), byId = {};
    used.forEach(function (u) { var P = u.P, pred = makePred(flt, {}), predB = base ? makePred(base, {}) : null;
      P.rows.forEach(function (r) { if (role !== "passer" && r[I.lid] != null && r[I.lid] >= 0 && pred(r) && ((role === "receiver" && r[I.kind] === "P") || (role === "rusher" && r[I.kind] !== "P" && r[I.kind] !== "X"))) { var le = byId[P.names[r[I.lid]]] || (byId[P.names[r[I.lid]]] = { n: blank(), b: blank() }); le.n.yards += r[I.lyd] || 0; if (r[I.td] && r[I.tdp] === r[I.lid]) le.n.td++; } var k = role === "receiver" ? r[I.id2] : r[I.id1]; if (k == null || k < 0) return; if (role === "passer" && !(r[I.kind] === "P" || r[I.kind] === "X" || r[I.kind] === "Z" || r[I.kind] === "S")) return; if (role === "rusher" && (r[I.kind] === "P" || r[I.kind] === "X")) return; if (role === "any") return; var id = P.names[k], e = byId[id] || (byId[id] = { n: blank(), b: blank() }); if (pred(r)) addRole(e.n, r, role); if (predB && predB(r)) addRole(e.b, r, role); }); });
    if (role !== "any") {
      var hb2 = !LOWER_BETTER[measure]; if (/share_of/.test(measure)) hb2 = null;
      var list = Object.keys(byId).map(function (id) { var e = byId[id]; return { id: id, plays: e.n.plays, v: val(e.n, base ? e.b : e.n) }; }).filter(function (x) { return x.v != null && (/^total_/.test(measure) ? x.plays > 0 : x.plays >= minP); });
      list.sort(function (a, b) { return hb2 === false ? a.v - b.v : b.v - a.v; });
      var me = list.map(function (x) { return x.id; }).indexOf(f.player_id);
      if (me > -1) { out.rank = me + 1; out.of = list.length; out.rank_pool = (role === "passer" ? "passers" : role === "rusher" ? "ball carriers" : "receivers") + " with at least " + minP + " such plays in the same seasons"; out.rank_note = hb2 === null ? "ranked high to low" : hb2 ? "1st is the highest" : "1st is the lowest"; }
      var top = list.slice(0, 5).map(function (x) { var nm2 = null; used.some(function (u) { var ix = idIndex(u.P); if (ix.nameOf[x.id]) { nm2 = ix.nameOf[x.id]; return true; } return false; }); return { id: x.id, name: nm2, value: rnd(x.v, measure), plays: x.plays }; });
      out.top_5 = top;
    }
  }
  if (notes.length) out.notes = notes;
  out.how = "Computed from nflverse play-by-play, regular season" + (measure === "epa_per_play" || measure === "success_rate" ? "; EPA and success come from the nflverse model" : "") + ". Rush plays include QB scrambles; kneels and spikes are left out unless asked.";
  return out;
}

function findInHistory(load, seasons, fullName) { // "Tom Brady" -> the id behind "T.Brady" with the most plays
  var parts = String(fullName || "").trim().split(/\s+/); if (parts.length < 2) return null;
  var want = (parts[0][0] + "." + parts.slice(1).join(" ")).toLowerCase().replace(/[^a-z.]/g, ""), cand = {};
  seasons.forEach(function (y) { var P = load(y); if (!P) return; var ix = idIndex(P);
    P.rows.forEach(function (r) { [[I.id1, I.n1, r[I.kind] === "P" || r[I.kind] === "X" || r[I.kind] === "Z" ? "passer" : "rusher"], [I.id2, I.n2, "receiver"]].forEach(function (c) { var ni = r[c[1]]; if (ni == null || ni < 0) return; var nm = String(P.names[ni]).toLowerCase().replace(/[^a-z.]/g, ""); if (nm !== want) return; var id = P.names[r[c[0]]]; var e = cand[id] || (cand[id] = { id: id, n: 0, roles: {} }); e.n++; e.roles[c[2]] = (e.roles[c[2]] || 0) + 1; }); }); });
  var list = Object.keys(cand).map(function (k) { return cand[k]; }).sort(function (a, b) { return b.n - a.n; }); if (!list.length) return null;
  var top = list[0], role = Object.keys(top.roles).sort(function (a, b) { return top.roles[b] - top.roles[a]; })[0];
  return { id: top.id, role: role, plays: top.n, ambiguous: list.length > 1 && list[1].n > top.n * 0.3 };
}
function rnd(v, m) { return m === "epa_per_play" ? Math.round(v * 1000) / 1000 : /^total_/.test(m) ? Math.round(v) : Math.round(v * 10) / 10; }

module.exports = { findInHistory: findInHistory, history: history, parseSeasons: parseSeasons, idIndex: idIndex, FRANCHISE: FRANCHISE, trajectory: trajectory, trajectoryKey: trajectoryKey, TRAJ_EXTRA: TRAJ_EXTRA, unavailableNotice: unavailableNotice, MISSING_MSG: MISSING_MSG, missingData: missingData, compact: compact, parseCsv: parseCsv, metrics: metrics, query: query, prep: prep, COLS: COLS, SPECS: SPECS, TYPES: TYPES };

// Builds data/plays.json from nflverse play-by-play, FTN charting and (when published) participation.
// Usage: node scripts/build_plays.js [play_by_play.csv.gz] [season]     (FTN_FILE / PART_FILE env vars can point at local copies)
const fs = require("fs"), path = require("path"), zlib = require("zlib"), PS = require("../lib/playstats.js");
const src = process.argv[2], season = process.argv[3] || (JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "snapshot.json"), "utf8")).meta || {}).season;
const REL = "https://github.com/nflverse/nflverse-data/releases/download/";
async function grab(url) { try { const r = await fetch(url); if (!r.ok) return null; return Buffer.from(await r.arrayBuffer()); } catch (e) { return null; } }
(async () => {
  let gz;
  if (src && fs.existsSync(src)) gz = fs.readFileSync(src);
  else { gz = await grab(REL + "pbp/play_by_play_" + season + ".csv.gz"); if (!gz) throw new Error("play-by-play download failed"); }
  const loc = (envName, url) => process.env[envName] && fs.existsSync(process.env[envName]) ? Promise.resolve(fs.readFileSync(process.env[envName])) : (process.env[envName] === "none" ? Promise.resolve(null) : grab(url));
  const [ftn, part] = await Promise.all([loc("FTN_FILE", REL + "ftn_charting/ftn_charting_" + season + ".csv"), loc("PART_FILE", REL + "pbp_participation/pbp_participation_" + season + ".csv")]);
  const P = PS.compact(zlib.gunzipSync(gz).toString("utf8"), season, { ftn: ftn && ftn.toString("utf8"), part: part && part.toString("utf8") });
  if (!P.rows.length) throw new Error("empty play-by-play file");
  const out = process.env.PLAYS_OUT || path.join(__dirname, "..", "data", "plays.json"); fs.writeFileSync(out + ".tmp", JSON.stringify(P)); fs.renameSync(out + ".tmp", out);
  console.log("plays:", P.rows.length, "through week", P.through_week, "| FTN charting:", P.has.ftn ? "yes" : "no", "| personnel:", P.has.personnel ? "yes" : "not published yet");
})().catch((e) => { console.error(e.message); process.exit(1); });

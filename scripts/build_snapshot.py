#!/usr/bin/env python3
"""Build a compact real-data snapshot from nflverse files for the Stat Desk page."""
import json, math, datetime
import numpy as np
import pandas as pd

import os
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get('NFL_RAW', os.path.join(HERE, 'nfl-data')).rstrip('/') + '/'
OUT = os.environ.get('NFL_OUT', os.path.join(HERE, 'snapshot.json'))
SEASON = int(os.environ.get('NFL_SEASON', '2026'))
FIRST = int(os.environ.get("NFL_FIRST", "1999"))
TODAY = datetime.date.fromisoformat(os.environ['NFL_TODAY']) if os.environ.get('NFL_TODAY') else datetime.date.today()

TEAMS = {
 'ARI': ('Arizona', 'Cardinals'), 'ATL': ('Atlanta', 'Falcons'), 'BAL': ('Baltimore', 'Ravens'),
 'BUF': ('Buffalo', 'Bills'), 'CAR': ('Carolina', 'Panthers'), 'CHI': ('Chicago', 'Bears'),
 'CIN': ('Cincinnati', 'Bengals'), 'CLE': ('Cleveland', 'Browns'), 'DAL': ('Dallas', 'Cowboys'),
 'DEN': ('Denver', 'Broncos'), 'DET': ('Detroit', 'Lions'), 'GB': ('Green Bay', 'Packers'),
 'HOU': ('Houston', 'Texans'), 'IND': ('Indianapolis', 'Colts'), 'JAX': ('Jacksonville', 'Jaguars'),
 'KC': ('Kansas City', 'Chiefs'), 'LA': ('Los Angeles', 'Rams'), 'LAC': ('Los Angeles', 'Chargers'),
 'LV': ('Las Vegas', 'Raiders'), 'MIA': ('Miami', 'Dolphins'), 'MIN': ('Minnesota', 'Vikings'),
 'NE': ('New England', 'Patriots'), 'NO': ('New Orleans', 'Saints'), 'NYG': ('New York', 'Giants'),
 'NYJ': ('New York', 'Jets'), 'PHI': ('Philadelphia', 'Eagles'), 'PIT': ('Pittsburgh', 'Steelers'),
 'SEA': ('Seattle', 'Seahawks'), 'SF': ('San Francisco', '49ers'), 'TB': ('Tampa Bay', 'Buccaneers'),
 'TEN': ('Tennessee', 'Titans'), 'WAS': ('Washington', 'Commanders'),
}
TEAM_FIX = {'OAK': 'LV', 'SD': 'LAC', 'STL': 'LA', 'LAR': 'LA', 'SDG': 'LAC', 'RAM': 'LA', 'PHO': 'ARI',
            'HST': 'HOU', 'WSH': 'WAS', 'JAC': 'JAX', 'RAI': 'LV', 'CRD': 'ARI', 'CLT': 'IND', 'NWE': 'NE',
            'NOR': 'NO', 'SFO': 'SF', 'TAM': 'TB', 'GNB': 'GB', 'KAN': 'KC', 'RAV': 'BAL', 'OTI': 'TEN',
            'SDG': 'LAC'}


def nan(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def f(x, n=2):
    try:
        if nan(x):
            return None
        return round(float(x), n)
    except Exception:
        return None


def i(x):
    try:
        if nan(x):
            return 0
        return int(round(float(x)))
    except Exception:
        return 0


def clean(d):
    return {k: v for k, v in d.items() if v is not None}


def rank_desc(s):
    return s.rank(ascending=False, method='min')


def rank_asc(s):
    return s.rank(ascending=True, method='min')


def tm(x):
    x = str(x)
    return TEAM_FIX.get(x, x)


# ---------------------------------------------------------------- games
G = pd.read_csv(D + 'games.csv', low_memory=False)
played = G[G.home_score.notna() & G.away_score.notna()].copy()
gmap = {r.game_id: r for r in played.itertuples()}


TEAM_WEEKS_EARLY = {}
for _r in played[played.game_type == 'REG'].itertuples():
    for _t in (tm(_r.home_team), tm(_r.away_team)):
        TEAM_WEEKS_EARLY.setdefault((int(_r.season), _t), set()).add(int(_r.week))


def result_str(game_id, team):
    g = gmap.get(game_id)
    if g is None:
        return None
    if team == tm(g.home_team):
        a, b = g.home_score, g.away_score
    else:
        a, b = g.away_score, g.home_score
    return ('W' if a > b else 'L' if a < b else 'T') + ' %d-%d' % (a, b)


games_table = []
for r in played.itertuples():
    games_table.append([int(r.season), int(r.week), str(r.game_type), str(r.gameday)[:10],
                        tm(r.away_team), int(r.away_score), tm(r.home_team), int(r.home_score),
                        0 if str(r.location) == 'Home' else 1, 1 if (not nan(r.div_game) and int(r.div_game) == 1) else 0])

# pre-1999 results (Super Bowl era) from FiveThirtyEight's public nfl-elo-game data (MIT licence, scores only).
# Franchise lineage as in that file (Oilers = Titans, Colts = Colts, Redskins = Commanders, Browns 1966-95 = Browns).
HIST_FIRST = int(os.environ.get('NFL_HIST_FIRST', '1966'))
games_hist = []
_hp = D + 'nfl_games_hist.csv'
if os.path.exists(_hp):
    _H = pd.read_csv(_hp)
    _fix = {'OAK': 'LV', 'WSH': 'WAS', 'LAR': 'LA', 'SD': 'LAC', 'STL': 'LA'}
    _H = _H[(_H.season >= HIST_FIRST) & (_H.season < 1999)].dropna(subset=['score1', 'score2'])
    for r in _H.sort_values('date').itertuples():
        h_, a_ = _fix.get(r.team1, r.team1), _fix.get(r.team2, r.team2)
        if h_ not in TEAMS or a_ not in TEAMS: continue
        games_hist.append([int(r.season), None, 'POST' if int(r.playoff) else 'REG', str(r.date)[:10], a_, int(r.score2), h_, int(r.score1), int(r.neutral), 0])
    print('pre-1999 games', len(games_hist), 'from', HIST_FIRST)
else:
    HIST_FIRST = 1999

# extended per-game context (same order as games_table): lines, roof, weather, primetime, rest, starting QBs and coaches
qb_names, coach_names = [], []
_qi, _ci = {}, {}


def _idx(tab, d, v):
    if nan(v) or str(v).strip() == '':
        return None
    v = str(v)
    if v not in d:
        d[v] = len(tab); tab.append(v)
    return d[v]


def _num(v, nd=1):
    return None if nan(v) else round(float(v), nd)


games_ext = []
for r in played.itertuples():
    roof = str(r.roof) if not nan(r.roof) else ''
    rc = 1 if roof in ('dome', 'closed') else 0 if roof in ('outdoors', 'open') else None
    gt_ = str(r.gametime) if not nan(r.gametime) else ''
    games_ext.append([_num(r.spread_line), _num(r.total_line), rc, _num(r.temp, 0), _num(r.wind, 0),
                      1 if gt_ and gt_ >= '19:00' else 0, _num(r.away_rest, 0), _num(r.home_rest, 0),
                      _idx(qb_names, _qi, r.away_qb_name), _idx(qb_names, _qi, r.home_qb_name),
                      _idx(coach_names, _ci, r.away_coach), _idx(coach_names, _ci, r.home_coach)])

# ---------------------------------------------------------------- play-by-play 2026
use = ['play_id', 'game_id', 'home_team', 'away_team', 'season_type', 'week', 'posteam', 'defteam', 'qtr', 'time',
       'down', 'ydstogo', 'desc', 'play_type', 'yards_gained', 'qb_dropback', 'qb_scramble', 'air_yards',
       'yards_after_catch', 'epa', 'wp', 'wpa', 'touchdown', 'field_goal_result', 'safety', 'interception',
       'sack', 'qb_hit', 'rush_attempt', 'pass_attempt', 'complete_pass', 'third_down_converted',
       'third_down_failed', 'success', 'cpoe', 'passer_player_id', 'receiver_player_id', 'rusher_player_id',
       'td_team', 'yardline_100', 'pass_oe', 'drive', 'pass_touchdown', 'rush_touchdown', 'fourth_down_converted',
       'fourth_down_failed', 'first_down_pass', 'first_down_rush', 'penalty', 'penalty_team', 'penalty_player_id', 'penalty_player_name',
       'penalty_yards', 'penalty_type']
pbp = pd.read_csv(D + 'play_by_play_2026.csv', low_memory=False, usecols=use)
reg = pbp[pbp.season_type == 'REG']
pl = reg[reg.play_type.isin(['pass', 'run']) & reg.epa.notna()].copy()
pl['expl'] = (((pl.play_type == 'pass') & (pl.yards_gained >= 20)) | ((pl.play_type == 'run') & (pl.yards_gained >= 10))).astype(int)

# ---------------------------------------------------------------- team metrics
off = pl.groupby('posteam').agg(epa=('epa', 'mean'), sr=('success', 'mean'), expl=('expl', 'mean'))
off_pass = pl[pl.play_type == 'pass'].groupby('posteam').epa.mean()
off_rush = pl[pl.play_type == 'run'].groupby('posteam').epa.mean()
dfn = pl.groupby('defteam').agg(epa=('epa', 'mean'), sr=('success', 'mean'), expl=('expl', 'mean'))
dfn_pass = pl[pl.play_type == 'pass'].groupby('defteam').epa.mean()
dfn_rush = pl[pl.play_type == 'run'].groupby('defteam').epa.mean()
t3c = reg.groupby('posteam').third_down_converted.sum()
t3f = reg.groupby('posteam').third_down_failed.sum()
t3 = (t3c / (t3c + t3f) * 100)

TW = pd.read_csv(D + 'stats_team_week_2026.csv', low_memory=False)
TWr = TW[TW.season_type == 'REG']
tw = TWr.groupby('team').sum(numeric_only=True)
takeaways = tw.def_interceptions + tw.fumble_recovery_opp
giveaways = tw.passing_interceptions + tw.sack_fumbles_lost + tw.rushing_fumbles_lost + tw.receiving_fumbles_lost

g26 = played[(played.season == SEASON) & (played.game_type == 'REG')]
rec = {}
for t in TEAMS:
    w = l = ti = pf = pa = 0
    for r in g26.itertuples():
        if r.home_team == t:
            a, b = r.home_score, r.away_score
        elif r.away_team == t:
            a, b = r.away_score, r.home_score
        else:
            continue
        pf += a; pa += b
        if a > b: w += 1
        elif a < b: l += 1
        else: ti += 1
    n = w + l + ti
    rec[t] = dict(w=w, l=l, t=ti, g=n, ppg=pf / n if n else 0, papg=pa / n if n else 0)
ppg = pd.Series({t: v['ppg'] for t, v in rec.items()})
papg = pd.Series({t: v['papg'] for t, v in rec.items()})

last_game = {}
for r in played[(played.season == SEASON)].sort_values('gameday').itertuples():
    last_game[r.home_team] = ('home', r)
    last_game[r.away_team] = ('away', r)

teams = {}
for t, (city, nick) in TEAMS.items():
    c = None
    if t in last_game:
        side, r = last_game[t]
        c = r.home_coach if side == 'home' else r.away_coach
    q = None
    rk = lambda s, asc=False: int((rank_asc(s) if asc else rank_desc(s))[t])
    rv = rec[t]
    teams[t] = clean(dict(
        abbr=t, city=city, nick=nick, coach=None if nan(c) else str(c),
        record='%d-%d%s' % (rv['w'], rv['l'], '-%d' % rv['t'] if rv['t'] else ''), games=rv['g'],
        ppg=f(rv['ppg'], 1), ppg_rank=rk(ppg), points_allowed_pg=f(rv['papg'], 1), points_allowed_rank=rk(papg, True),
        offense=clean(dict(
            epa_per_play=f(off.epa[t], 3), epa_rank=rk(off.epa), success_rate_pct=f(off.sr[t] * 100, 1), success_rank=rk(off.sr),
            pass_epa_per_play=f(off_pass[t], 3), pass_epa_rank=rk(off_pass),
            rush_epa_per_play=f(off_rush[t], 3), rush_epa_rank=rk(off_rush),
            explosive_play_rate_pct=f(off.expl[t] * 100, 1), explosive_rank=rk(off.expl),
            third_down_pct=f(t3[t], 1), third_down_rank=rk(t3))),
        defense=clean(dict(
            epa_per_play_allowed=f(dfn.epa[t], 3), epa_allowed_rank_1_is_best=rk(dfn.epa, True),
            pass_epa_allowed=f(dfn_pass[t], 3), pass_defense_rank_1_is_best=rk(dfn_pass, True),
            rush_epa_allowed=f(dfn_rush[t], 3), run_defense_rank_1_is_best=rk(dfn_rush, True),
            success_rate_allowed_pct=f(dfn.sr[t] * 100, 1),
            sacks=i(tw.def_sacks[t]), sacks_rank=rk(tw.def_sacks),
            takeaways=i(takeaways[t]), takeaways_rank=rk(takeaways))),
        giveaways=i(giveaways[t]), turnover_margin=i(takeaways[t] - giveaways[t])))

# ---------------------------------------------------------------- extra team facts
DIV = {
 'AFC East': ['BUF', 'MIA', 'NE', 'NYJ'], 'AFC North': ['BAL', 'CIN', 'CLE', 'PIT'],
 'AFC South': ['HOU', 'IND', 'JAX', 'TEN'], 'AFC West': ['DEN', 'KC', 'LV', 'LAC'],
 'NFC East': ['DAL', 'NYG', 'PHI', 'WAS'], 'NFC North': ['CHI', 'DET', 'GB', 'MIN'],
 'NFC South': ['ATL', 'CAR', 'NO', 'TB'], 'NFC West': ['ARI', 'LA', 'SF', 'SEA'],
}
DIV_OF = {t: d for d, ts in DIV.items() for t in ts}
CONF_OF = {t: d.split()[0] for d, ts in DIV.items() for t in ts}

rz = reg[(reg.yardline_100 <= 20) & reg.play_type.isin(['pass', 'run'])].copy()
rz['td_off'] = ((rz.pass_touchdown == 1) | (rz.rush_touchdown == 1)).astype(int)
rz_off = rz.groupby(['game_id', 'posteam', 'drive']).td_off.max().reset_index().groupby('posteam').td_off.agg(['mean', 'size'])
rz_def = rz.groupby(['game_id', 'defteam', 'drive']).td_off.max().reset_index().groupby('defteam').td_off.agg(['mean', 'size'])
f4c = reg.groupby('posteam').fourth_down_converted.sum()
f4f = reg.groupby('posteam').fourth_down_failed.sum()
t3c_d = reg.groupby('defteam').third_down_converted.sum()
t3f_d = reg.groupby('defteam').third_down_failed.sum()
t3_def = t3c_d / (t3c_d + t3f_d) * 100
plays_n = pl.groupby('posteam').size()
poe = pl.groupby('posteam').pass_oe.mean()
dbk_t = reg[(reg.qb_dropback == 1) & reg.epa.notna()]
db_off = dbk_t.groupby('posteam').agg(n=('epa', 'size'), sk=('sack', 'sum'), hit=('qb_hit', 'sum'))
db_def = dbk_t.groupby('defteam').agg(n=('epa', 'size'), sk=('sack', 'sum'), hit=('qb_hit', 'sum'))
pen = TWr.groupby('team')[['penalties', 'penalty_yards']].sum()

res_by = {t: [] for t in TEAMS}
for r in g26.sort_values(['gameday', 'week']).itertuples():
    dv = (not nan(r.div_game)) and int(r.div_game) == 1
    res_by[r.home_team].append(dict(opp=r.away_team, pf=r.home_score, pa=r.away_score, home=True, div=dv))
    res_by[r.away_team].append(dict(opp=r.home_team, pf=r.away_score, pa=r.home_score, home=False, div=dv))

up = G[(G.season == SEASON) & (G.game_type == 'REG') & (G.home_score.isna())]
nxt = {t: [] for t in TEAMS}
for r in up.sort_values(['gameday', 'week']).itertuples():
    dv = (not nan(r.div_game)) and int(r.div_game) == 1
    nxt[r.home_team].append(dict(week=int(r.week), date=str(r.gameday)[:10], opponent=r.away_team, home=True, divisional=dv))
    nxt[r.away_team].append(dict(week=int(r.week), date=str(r.gameday)[:10], opponent=r.home_team, home=False, divisional=dv))

dsince = {t: [0, 0, 0] for t in TEAMS}
for r in played[(played.game_type == 'REG') & (played.season >= FIRST) & (played.div_game == 1)].itertuples():
    a, b = r.home_score, r.away_score
    for t, x, y in ((tm(r.home_team), a, b), (tm(r.away_team), b, a)):
        if t in dsince:
            dsince[t][0 if x > y else 1 if x < y else 2] += 1


def wl(items):
    w = sum(1 for x in items if x['pf'] > x['pa'])
    l = sum(1 for x in items if x['pf'] < x['pa'])
    t_ = len(items) - w - l
    return '%d-%d%s' % (w, l, '-%d' % t_ if t_ else ''), w, l, t_


def winpct(t, only_div=False):
    items = [x for x in res_by[t] if x['div']] if only_div else res_by[t]
    _, w, l, t_ = wl(items)
    n = w + l + t_
    return (w + .5 * t_) / n if n else 0


def letter(x):
    return 'W' if x['pf'] > x['pa'] else 'L' if x['pf'] < x['pa'] else 'T'


def streak_of(items):
    if not items:
        return None
    s = letter(items[-1]); n = 0
    for x in reversed(items):
        if letter(x) == s: n += 1
        else: break
    return '%s%d' % (s, n)


def sos(opps):
    v = [winpct(o) for o in opps]
    return sum(v) / len(v) if v else 0


sos_p = pd.Series({t: sos([x['opp'] for x in res_by[t]]) for t in TEAMS})
sos_r = pd.Series({t: sos([x['opponent'] for x in nxt[t]]) for t in TEAMS})


def rkv(series, t, asc=False):
    return int((rank_asc(series) if asc else rank_desc(series))[t])


def per(series_num, series_den, t, mult=100):
    return f(series_num[t] / series_den[t] * mult, 1)


f4_att = f4c + f4f
for t in TEAMS:
    T = teams[t]; items = res_by[t]; gm = max(rec[t]['g'], 1)
    T['division'] = DIV_OF[t]; T['conference'] = CONF_OF[t]
    T['home_record'] = wl([x for x in items if x['home']])[0]
    T['road_record'] = wl([x for x in items if not x['home']])[0]
    T['division_record_2026'] = wl([x for x in items if x['div']])[0]
    T['conference_record_2026'] = wl([x for x in items if CONF_OF.get(x['opp']) == CONF_OF[t]])[0]
    T['point_diff'] = int(sum(x['pf'] - x['pa'] for x in items))
    T['last_5'] = '-'.join(letter(x) for x in items[-5:])
    T['streak'] = streak_of(items)
    w_, l_, t_ = dsince[t]
    T['division_record_in_history'] = '%d-%d%s' % (w_, l_, '-%d' % t_ if t_ else '')
    T['opponents_win_pct_so_far'] = f(sos_p[t] * 100, 1); T['schedule_so_far_rank_1_is_hardest'] = rkv(sos_p, t)
    T['remaining_opponents_win_pct'] = f(sos_r[t] * 100, 1); T['remaining_schedule_rank_1_is_hardest'] = rkv(sos_r, t)
    T['next_games'] = nxt[t][:4]
    T['games_remaining'] = len(nxt[t]); T['divisional_games_remaining'] = sum(1 for x in nxt[t] if x['divisional'])
    o = T.setdefault('offense', {}); d = T.setdefault('defense', {})
    o['red_zone_td_pct'] = f(rz_off['mean'][t] * 100, 1); o['red_zone_td_rank'] = rkv(rz_off['mean'], t); o['red_zone_trips'] = int(rz_off['size'][t])
    o['fourth_down_conversions'] = '%d-of-%d' % (i(f4c[t]), i(f4_att[t]))
    o['plays_per_game'] = f(plays_n[t] / gm, 1); o['pace_rank'] = rkv(plays_n, t)
    if not nan(poe[t]): o['pass_rate_over_expected_pts'] = f(poe[t], 1)
    o['sack_rate_allowed_pct'] = per(db_off.sk, db_off.n, t); o['sack_rate_allowed_rank_1_is_best'] = rkv(db_off.sk / db_off.n, t, True)
    o['qb_hit_rate_allowed_pct'] = per(db_off.hit, db_off.n, t)
    d['red_zone_td_pct_allowed'] = f(rz_def['mean'][t] * 100, 1); d['red_zone_defense_rank_1_is_best'] = rkv(rz_def['mean'], t, True)
    d['third_down_pct_allowed'] = f(t3_def[t], 1); d['third_down_defense_rank_1_is_best'] = rkv(t3_def, t, True)
    d['sack_rate_pct'] = per(db_def.sk, db_def.n, t); d['sack_rate_rank'] = rkv(db_def.sk / db_def.n, t)
    d['qb_hit_rate_pct'] = per(db_def.hit, db_def.n, t)
    d['explosive_play_rate_allowed_pct'] = f(dfn.expl[t] * 100, 1)
    T['discipline'] = dict(penalties_per_game=f(pen.penalties[t] / gm, 1), penalty_yards_per_game=f(pen.penalty_yards[t] / gm, 1),
                           fewest_penalty_yards_rank=rkv(pen.penalty_yards, t, True))

divisions = {}
for dname, ts in DIV.items():
    order = sorted(ts, key=lambda t: (-winpct(t), -winpct(t, True), -teams[t]['point_diff']))
    lead = order[0]
    lw, ll = wl(res_by[lead])[1], wl(res_by[lead])[2]
    rows = []
    for k, t in enumerate(order):
        _, w, l, _t = wl(res_by[t])
        teams[t]['division_rank'] = k + 1
        teams[t]['games_behind_division_leader'] = ((lw - w) + (l - ll)) / 2
        rows.append(dict(rank=k + 1, team=t, nickname=TEAMS[t][1], record=teams[t]['record'], division_record=teams[t]['division_record_2026'],
                         point_diff=teams[t]['point_diff'], streak=teams[t]['streak'], last_5=teams[t]['last_5'],
                         games_behind=teams[t]['games_behind_division_leader'], divisional_games_remaining=teams[t]['divisional_games_remaining']))
    divisions[dname] = dict(teams=order, standings=rows)

# ---------------------------------------------------------------- model odds (ratings + season simulation)
from math import erf, sqrt


def _phi(x):
    return 0.5 * (1 + erf(x / sqrt(2)))


def _imp(ml):
    ml = float(ml)
    return (-ml) / (-ml + 100) if ml < 0 else 100 / (ml + 100)


tlist = sorted(TEAMS)
tix = {t: k for k, t in enumerate(tlist)}
obs = played[(played.game_type == 'REG') & played.season.isin([SEASON - 1, SEASON])]
rows_, ys_, ws_, hf_ = [], [], [], []
for r in obs.itertuples():
    x = np.zeros(len(tlist))
    x[tix[tm(r.home_team)]] += 1; x[tix[tm(r.away_team)]] -= 1
    rows_.append(x); ys_.append(float(r.home_score - r.away_score)); ws_.append(1.0 if r.season == SEASON else 0.5)
    hf_.append(0.0 if str(r.location) != 'Home' else 1.0)
X = np.array(rows_); y = np.array(ys_); w = np.array(ws_); hf = np.array(hf_)
A = np.hstack([X, hf[:, None]])
lam = 3.0
reg_m = np.eye(A.shape[1]) * lam; reg_m[-1, -1] = 0.0
beta = np.linalg.solve(A.T @ (A * w[:, None]) + reg_m, A.T @ (w * y))
rating = beta[:-1] - beta[:-1].mean(); HFA = float(beta[-1])
resid = y - A @ beta
SD = float(min(14.5, max(12.5, np.sqrt((w * resid ** 2).sum() / w.sum()))))
RATING = {t: float(rating[tix[t]]) for t in tlist}
LINE_W = 0.7   # weight on the posted line when the schedule file has one


def exp_margin(home, away, spread_home=None, neutral=False):
    m = RATING[home] - RATING[away] + (0 if neutral else HFA)
    if spread_home is not None and not nan(spread_home):
        return LINE_W * float(spread_home) + (1 - LINE_W) * m, 'posted line blended with ratings'
    return m, 'ratings'


ng = len(up)
gh = np.array([tix[tm(r.home_team)] for r in up.itertuples()]); ga = np.array([tix[tm(r.away_team)] for r in up.itertuples()])
gdiv = np.array([(not nan(r.div_game)) and int(r.div_game) == 1 for r in up.itertuples()])
pH = np.array([_phi(exp_margin(tm(r.home_team), tm(r.away_team), r.spread_line, str(r.location) != 'Home')[0] / SD) for r in up.itertuples()])
base_pts = np.zeros(len(tlist)); base_w = np.zeros(len(tlist)); base_dw = np.zeros(len(tlist))
for t in TEAMS:
    for x_ in res_by[t]:
        v = 1.0 if x_['pf'] > x_['pa'] else 0.5 if x_['pf'] == x_['pa'] else 0.0
        base_pts[tix[t]] += v
        if x_['div']: base_dw[tix[t]] += v
rng = np.random.default_rng(2026)
NS = 20000
Wn = np.tile(base_pts, (NS, 1)); DW = np.tile(base_dw, (NS, 1))
for k in range(ng):
    hw = rng.random(NS) < pH[k]
    Wn[:, gh[k]] += hw; Wn[:, ga[k]] += ~hw
    if gdiv[k]:
        DW[:, gh[k]] += hw; DW[:, ga[k]] += ~hw
noise = rng.random((NS, len(tlist)))
S = Wn * 1000 + DW * 1 + noise * 0.5
p_div = np.zeros(len(tlist)); p_po = np.zeros(len(tlist)); p_bye = np.zeros(len(tlist))
for conf in ('AFC', 'NFC'):
    div_win = np.zeros((NS, len(tlist)), dtype=bool)
    for dn, ts in DIV.items():
        if not dn.startswith(conf): continue
        idx = [tix[t] for t in ts]
        win = np.argmax(S[:, idx], axis=1)
        for j, ti in enumerate(idx):
            div_win[:, ti] = (win == j)
    cidx = [tix[t] for t in tlist if CONF_OF[t] == conf]
    wc_score = np.where(div_win, -1e9, Wn * 1000 + noise * 0.5)
    order = np.argsort(-wc_score[:, cidx], axis=1)[:, :3]
    wc = np.zeros((NS, len(tlist)), dtype=bool)
    for j in range(3):
        wc[np.arange(NS), np.array(cidx)[order[:, j]]] = True
    po = div_win | wc
    ds = np.where(div_win, Wn * 1000 + DW + noise * 0.5, -1e9)
    top = np.argmax(ds[:, cidx], axis=1)
    bye = np.zeros((NS, len(tlist)), dtype=bool)
    bye[np.arange(NS), np.array(cidx)[top]] = True
    for t in tlist:
        k = tix[t]
        if CONF_OF[t] != conf: continue
        p_div[k] = div_win[:, k].mean(); p_po[k] = po[:, k].mean(); p_bye[k] = bye[:, k].mean()
exp_w = Wn.mean(axis=0)
pc = lambda v: round(float(v) * 100, 1)
model_games = []
for r in up.sort_values(['gameday', 'week']).itertuples():
    h, a = tm(r.home_team), tm(r.away_team)
    em, basis = exp_margin(h, a, r.spread_line, str(r.location) != 'Home')
    mrow = dict(week=int(r.week), date=str(r.gameday)[:10], away=a, home=h, model_home_win_pct=pc(_phi(em / SD)), expected_home_margin=round(float(em), 1), basis=basis)
    if not nan(r.spread_line): mrow['posted_home_spread'] = float(r.spread_line)  # positive = home favored
    if not nan(r.total_line): mrow['posted_total'] = float(r.total_line)
    if not nan(r.home_moneyline) and not nan(r.away_moneyline):
        ih, ia = _imp(r.home_moneyline), _imp(r.away_moneyline)
        mrow['posted_home_moneyline'] = int(r.home_moneyline); mrow['posted_away_moneyline'] = int(r.away_moneyline)
        mrow['line_home_win_pct_no_vig'] = pc(ih / (ih + ia))
    model_games.append(mrow)
for t in TEAMS:
    k = tix[t]
    nl = []
    for r in up.sort_values(['gameday', 'week']).itertuples():
        h, a = tm(r.home_team), tm(r.away_team)
        if t not in (h, a): continue
        em, basis = exp_margin(h, a, r.spread_line, str(r.location) != 'Home')
        ph = _phi(em / SD)
        nl.append(dict(week=int(r.week), opponent=(a if t == h else h), home=(t == h), win_pct=pc(ph if t == h else 1 - ph)))
        if len(nl) == 4: break
    teams[t]['model_odds'] = dict(rating_points_vs_average=round(RATING[t], 1), projected_wins=round(float(exp_w[k]), 1),
        division_title_pct=pc(p_div[k]), playoff_pct=pc(p_po[k]), first_round_bye_pct=pc(p_bye[k]), next_games_win_pct=nl,
        note='Stat Desk model, not a market price. Ratings come from 2025 and 2026 results; 20,000 simulated seasons; tiebreakers simplified (division record, then a coin flip).')
model = dict(method='Ridge-regression team ratings on 2025 (half weight) and 2026 game margins, home-field edge, normal game margins, 20,000 season simulations. Posted lines blended in at %d%% when the schedule file has one. Tiebreakers simplified.' % int(LINE_W * 100),
             simulations=NS, home_field_points=round(HFA, 2), game_sd_points=round(SD, 1), ratings={t: round(RATING[t], 2) for t in tlist}, games=model_games)
print('model: hfa %.2f sd %.1f; top rated %s' % (HFA, SD, sorted(RATING, key=RATING.get, reverse=True)[:4]))

# ---------------------------------------------------------------- weekly player stats
frames = []
for y in range(FIRST, SEASON + 1):
    d = pd.read_csv(D + 'stats_player_week_%d.csv' % y, low_memory=False)
    frames.append(d)
W = pd.concat(frames, ignore_index=True); del frames
for c in W.columns:  # 28 seasons of weekly stats: smaller number types keep the update inside a laptop's memory
    k = W[c].dtype.kind
    if k == 'f': W[c] = W[c].fillna(0).astype('float32')
    elif k == 'i' and W[c].abs().max() < 2**31: W[c] = W[c].astype('int32')
W = W[W.player_id.notna() & W.player_display_name.notna() & ~W.player_id.astype(str).isin(['0', '', 'nan'])].copy()  # old seasons have a few unnamed rows
W['team'] = W.team.map(tm)
W['opponent_team'] = W.opponent_team.map(tm)
for c in W.columns:
    if W[c].dtype.kind in 'fi':
        W[c] = W[c].fillna(0)
W['tkl_total'] = W.def_tackles_solo + W.def_tackle_assists


def pg(p):
    p = str(p)
    if p in ('QB',): return 'QB'
    if p in ('RB', 'FB', 'HB'): return 'RB'
    if p == 'WR': return 'WR'
    if p == 'TE': return 'TE'
    if p in ('DE', 'DT', 'NT', 'DL', 'LB', 'ILB', 'OLB', 'MLB', 'CB', 'S', 'SS', 'FS', 'DB'): return 'DEF'
    return None


W['grp'] = W.position.map(pg)
W = W[W.grp.notna()].copy()

KEYS = {
 'QB': [('cmp', 'completions'), ('att', 'attempts'), ('yds', 'passing_yards'), ('td', 'passing_tds'), ('int', 'passing_interceptions'), ('sacked', 'sacks_suffered'), ('epa', 'passing_epa'), ('rush_yds', 'rushing_yards')],
 'RB': [('car', 'carries'), ('yds', 'rushing_yards'), ('td', 'rushing_tds'), ('epa', 'rushing_epa'), ('tgt', 'targets'), ('rec', 'receptions'), ('rec_yds', 'receiving_yards'), ('rec_td', 'receiving_tds')],
 'WR': [('tgt', 'targets'), ('rec', 'receptions'), ('yds', 'receiving_yards'), ('td', 'receiving_tds'), ('epa', 'receiving_epa'), ('air_yds', 'receiving_air_yards')],
 'DEF': [('sacks', 'def_sacks'), ('qb_hits', 'def_qb_hits'), ('tfl', 'def_tackles_for_loss'), ('ints', 'def_interceptions'), ('pass_def', 'def_pass_defended'), ('tackles', 'tkl_total'), ('forced_fumbles', 'def_fumbles_forced')],
}
KEYS['TE'] = KEYS['WR']


def line(grp, r):
    if grp == 'QB':
        s = '%d/%d, %d yds, %d TD, %d INT' % (r.completions, r.attempts, r.passing_yards, r.passing_tds, r.passing_interceptions)
        if r.carries >= 3:
            s += '; %d rush for %d' % (r.carries, r.rushing_yards)
        return s
    if grp == 'RB':
        s = '%d car, %d yds' % (r.carries, r.rushing_yards)
        if r.rushing_tds: s += ', %d TD' % r.rushing_tds
        if r.targets: s += '; %d rec, %d yds' % (r.receptions, r.receiving_yards)
        if r.receiving_tds: s += ', %d TD' % r.receiving_tds
        return s
    if grp in ('WR', 'TE'):
        s = '%d rec on %d tgt, %d yds' % (r.receptions, r.targets, r.receiving_yards)
        if r.receiving_tds: s += ', %d TD' % r.receiving_tds
        return s
    parts = ['%d tkl' % r.tkl_total]
    if r.def_sacks: parts.append('%g sack' % r.def_sacks)
    if r.def_interceptions: parts.append('%d INT' % r.def_interceptions)
    if r.def_pass_defended: parts.append('%d PD' % r.def_pass_defended)
    if r.def_tackles_for_loss: parts.append('%d TFL' % r.def_tackles_for_loss)
    return ', '.join(parts)


def sums(rows, grp):
    out = {}
    for k, c in KEYS[grp]:
        v = rows[c].sum()
        out[k] = round(float(v), 1) if k in ('epa', 'sacks') or k == 'air_yds' and False else (round(float(v), 1) if k == 'epa' else int(round(float(v))) if k != 'sacks' else round(float(v), 1))
    return out


# 2026 aggregates
r26 = W[(W.season == SEASON) & (W.season_type == 'REG')]
agg = r26.groupby('player_id').sum(numeric_only=True)
meta = r26.sort_values('week').groupby('player_id').last()
team_tgt = r26.groupby('team').targets.sum()
team_air = r26.groupby('team').receiving_air_yards.sum()
games_played = r26.groupby('player_id').size()

# pbp-based advanced metrics
dbk = reg[(reg.qb_dropback == 1) & reg.epa.notna()].copy()
dbk['pid'] = np.where(dbk.qb_scramble == 1, dbk.rusher_player_id, dbk.passer_player_id)
qbm = dbk.groupby('pid').agg(n=('epa', 'size'), epa=('epa', 'mean'), sr=('success', 'mean'), wpa=('wpa', 'sum'), sacks=('sack', 'sum'), hits=('qb_hit', 'sum'))
cp = reg[(reg.pass_attempt == 1) & reg.cpoe.notna()].groupby('passer_player_id').cpoe.mean()
adot = reg[(reg.pass_attempt == 1) & reg.air_yards.notna()].groupby('passer_player_id').air_yards.mean()
rb = reg[(reg.rush_attempt == 1) & (reg.qb_scramble != 1) & reg.epa.notna()].copy()
rb['expl'] = (rb.yards_gained >= 10).astype(int)
rbm = rb.groupby('rusher_player_id').agg(n=('epa', 'size'), epa=('epa', 'mean'), sr=('success', 'mean'), expl=('expl', 'mean'))
rc = reg[(reg.pass_attempt == 1) & reg.receiver_player_id.notna() & reg.epa.notna()]
rcm = rc.groupby('receiver_player_id').agg(n=('epa', 'size'), epa=('epa', 'mean'), adot=('air_yards', 'mean'))

# bios
P = pd.read_csv(D + 'players.csv', low_memory=False).set_index('gsis_id')
DP = pd.read_csv(D + 'draft_picks.csv', low_memory=False)
dpi = DP[DP.gsis_id.notna()].drop_duplicates('gsis_id').set_index('gsis_id')

# ---------------------------------------------------------------- penalties (play-by-play, regular season)
PRE_SNAP = {'False Start', 'Delay of Game', 'Defensive Offside', 'Offensive Offside', 'Neutral Zone Infraction', 'Encroachment',
            'Illegal Formation', 'Illegal Shift', 'Defensive Too Many Men on Field', 'Offensive Too Many Men on Field',
            'Illegal Motion', 'Illegal Substitution'}
pen_rows = reg[(reg.penalty == 1) & reg.penalty_team.notna() & reg.penalty_type.notna()].copy()
pen_rows['pt'] = pen_rows.penalty_team.map(tm)
pen_rows['other'] = [tm(r.away_team) if tm(r.penalty_team) == tm(r.home_team) else tm(r.home_team) for r in pen_rows.itertuples()]
pen_rows['yds'] = pen_rows.penalty_yards.fillna(0)
team_gp = {t: max(int(teams[t]['games']), 1) for t in teams}


def top_types(sub, n):
    g_ = sub.groupby('penalty_type').agg(n=('yds', 'size'), y=('yds', 'sum')).sort_values(['n', 'y'], ascending=False).head(n)
    return [dict(type=k, count=int(v.n), yards=int(v.y)) for k, v in g_.iterrows()]


committed = pen_rows.groupby('pt').size()
drawn = pen_rows.groupby('other').size()
pre = pen_rows[pen_rows.penalty_type.isin(PRE_SNAP)].groupby('pt').size()
for t in teams:
    cm, dr = int(committed.get(t, 0)), int(drawn.get(t, 0))
    d = teams[t].setdefault('discipline', {})
    d.update(dict(
        accepted_penalties=cm, accepted_penalties_per_game=f(cm / team_gp[t], 1),
        fewest_penalties_rank_1_is_fewest=int(rank_asc(committed.reindex(list(teams)).fillna(0))[t]),
        pre_snap_penalties=int(pre.get(t, 0)), pre_snap_share_pct=f(100 * int(pre.get(t, 0)) / cm, 0) if cm else None,
        penalties_by_type=top_types(pen_rows[pen_rows.pt == t], 6),
        penalties_drawn=dr, penalties_drawn_per_game=f(dr / team_gp[t], 1),
        most_penalties_drawn_rank_1_is_most=int(rank_desc(drawn.reindex(list(teams)).fillna(0))[t]),
        penalties_drawn_by_type=top_types(pen_rows[pen_rows.other == t], 4),
        penalty_note='Counts are accepted penalties from play-by-play, regular season. "Drawn" is the opponent\'s accepted penalties in this team\'s games. They can differ by one or two from official team totals.'))
    d['_players'] = None
    del d['_players']
pen_players = {}
pr = pen_rows[pen_rows.penalty_player_id.notna()]
for pid, sub in pr.groupby('penalty_player_id'):
    info = P.loc[pid] if pid in P.index else None
    nm = str(info.display_name) if info is not None and not nan(info.display_name) else str(sub.penalty_player_name.iloc[0])
    pos = str(info.position) if info is not None and not nan(info.position) else None
    tms = sub.pt.value_counts()
    pen_players[pid] = clean(dict(name=nm, team=str(tms.index[0]), pos=pos, n=int(len(sub)), yards=int(sub.yds.sum()),
                                  types={k: int(v) for k, v in sub.penalty_type.value_counts().items()}))
pen_team_types = {t: {k: [int(v.n), int(v.y)] for k, v in pen_rows[pen_rows.pt == t].groupby('penalty_type').agg(n=('yds', 'size'), y=('yds', 'sum')).iterrows()} for t in teams}
pen_drawn_types = {t: {k: [int(v.n), int(v.y)] for k, v in pen_rows[pen_rows.other == t].groupby('penalty_type').agg(n=('yds', 'size'), y=('yds', 'sum')).iterrows()} for t in teams}
print('penalty rows', len(pen_rows), 'penalty players', len(pen_players))


def ht(h):
    if nan(h): return None
    h = int(h)
    return '%d-%d' % (h // 12, h % 12)


def bio(pid):
    if pid not in P.index:
        return {}
    r = P.loc[pid]
    out = {}
    if not nan(r.college_name): out['college'] = str(r.college_name)
    if not nan(r.college_conference): out['conference'] = str(r.college_conference)
    if not nan(r.draft_year):
        out['draft'] = clean(dict(year=int(r.draft_year), round=None if nan(r.draft_round) else int(r.draft_round),
                                  pick=None if nan(r.draft_pick) else int(r.draft_pick), team=None if nan(r.draft_team) else tm(r.draft_team)))
    else:
        out['draft'] = {'status': 'undrafted'}
    if not nan(r.birth_date):
        try:
            bd = datetime.date.fromisoformat(str(r.birth_date)[:10])
            out['age'] = int((TODAY - bd).days // 365.25)
        except Exception:
            pass
    h = ht(r.height)
    if h: out['height'] = h
    if not nan(r.weight): out['weight'] = int(r.weight)
    if not nan(r.rookie_season): out['rookie_season'] = int(r.rookie_season)
    if not nan(r.years_of_experience): out['years_of_experience'] = int(r.years_of_experience)
    if not nan(r.jersey_number): out['jersey'] = int(r.jersey_number)
    if pid in dpi.index:
        d = dpi.loc[pid]
        if i(d.probowls): out['pro_bowls'] = i(d.probowls)
        if i(d.allpro): out['all_pro'] = i(d.allpro)
        if not nan(d.car_av): out['career_av'] = i(d.car_av)
        if i(d.hof): out['hall_of_fame'] = True
    return out


# choose included players
inc = []
for pid, r in agg.iterrows():
    grp = meta.loc[pid, 'grp']
    if grp == 'QB' and r.attempts >= 20: inc.append(pid)
    elif grp == 'RB' and (r.carries >= 25 or r.targets >= 15): inc.append(pid)
    elif grp in ('WR', 'TE') and r.targets >= 12: inc.append(pid)
    elif grp == 'DEF' and (r.tkl_total >= 20 or r.def_sacks >= 1 or r.def_interceptions >= 1 or r.def_pass_defended >= 3): inc.append(pid)
inc = set(inc)

# ranks within pools
def pool_rank(ids, series, asc=False):
    s = series.reindex(list(ids)).dropna()
    return (rank_asc(s) if asc else rank_desc(s)).astype(int).to_dict(), len(s)


qb_ids = [p for p in inc if meta.loc[p, 'grp'] == 'QB' and p in qbm.index and qbm.n[p] >= 120]
rb_ids = [p for p in inc if meta.loc[p, 'grp'] == 'RB' and p in rbm.index and rbm.n[p] >= 60]
rc_ids = [p for p in inc if meta.loc[p, 'grp'] in ('WR', 'TE') and p in rcm.index and rcm.n[p] >= 30]
def_ids = [p for p in inc if meta.loc[p, 'grp'] == 'DEF']

R = {}
R['qb_epa'] = pool_rank(qb_ids, qbm.epa)
R['qb_cpoe'] = pool_rank(qb_ids, cp)
R['qb_sr'] = pool_rank(qb_ids, qbm.sr)
R['qb_yds'] = pool_rank(qb_ids, agg.passing_yards)
R['qb_td'] = pool_rank(qb_ids, agg.passing_tds)
R['rb_epa'] = pool_rank(rb_ids, rbm.epa)
R['rb_sr'] = pool_rank(rb_ids, rbm.sr)
R['rb_expl'] = pool_rank(rb_ids, rbm.expl)
R['rb_yds'] = pool_rank(rb_ids, agg.rushing_yards)
tgt_per = (agg.receptions / agg.targets.replace(0, np.nan))
ypt = agg.receiving_yards / agg.targets.replace(0, np.nan)
R['rc_epa'] = pool_rank(rc_ids, rcm.epa)
R['rc_ypt'] = pool_rank(rc_ids, ypt)
R['rc_yds'] = pool_rank(rc_ids, agg.receiving_yards)
R['rc_td'] = pool_rank(rc_ids, agg.receiving_tds)
R['def_sacks'] = pool_rank(def_ids, agg.def_sacks)
R['def_hits'] = pool_rank(def_ids, agg.def_qb_hits)
R['def_ints'] = pool_rank(def_ids, agg.def_interceptions)
R['def_tfl'] = pool_rank(def_ids, agg.def_tackles_for_loss)


def rk(key, pid):
    d, n = R[key]
    return d.get(pid)


def passer_rating(r):
    a, c, y, t, n = r.attempts, r.completions, r.passing_yards, r.passing_tds, r.passing_interceptions
    if a <= 0: return None
    cl = lambda x: max(0, min(2.375, x))
    return (cl((c / a - .3) * 5) + cl((y / a - 3) * .25) + cl(t / a * 20) + cl(2.375 - n / a * 25)) / 6 * 100


# situational splits from play-by-play (regular season)
sit = {}
_pa = reg[(reg.pass_attempt == 1) & reg.passer_player_id.notna()].copy()
_pa['rz'] = _pa.yardline_100 <= 20
_pa['deep'] = _pa.air_yards >= 20
_db = reg[(reg.qb_dropback == 1) & reg.passer_player_id.notna() & reg.epa.notna()].copy()


def _pass_line(x):
    n = len(x)
    if n == 0: return None
    return dict(att=int(n), comp=int(x.complete_pass.sum()), yards=int(x.yards_gained.fillna(0).sum()), td=int(x.pass_touchdown.fillna(0).sum()),
                int=int(x.interception.fillna(0).sum()), first_downs=int(x.first_down_pass.fillna(0).sum()))


for pid_, x in _pa.groupby('passer_player_id'):
    d = {}
    t3 = x[x.down == 3]; rz_ = x[x.rz]; dp = x[x.deep]
    if len(t3) >= 8: d['third_down'] = _pass_line(t3)
    if len(rz_) >= 6: d['red_zone'] = _pass_line(rz_)
    if len(dp) >= 6: d['deep_20plus_air_yards'] = _pass_line(dp)
    dd = _db[_db.passer_player_id == pid_]
    if len(dd[dd.down == 3]) >= 8: d.setdefault('third_down', {})['epa_per_dropback'] = f(dd[dd.down == 3].epa.mean(), 3)
    if len(dd[dd.yardline_100 <= 20]) >= 6: d.setdefault('red_zone', {})['epa_per_dropback'] = f(dd[dd.yardline_100 <= 20].epa.mean(), 3)
    if d: sit[pid_] = d
for pid_, x in _pa[_pa.receiver_player_id.notna()].groupby('receiver_player_id'):
    d = {}
    for key, sub, mn in (('third_down', x[x.down == 3], 4), ('red_zone', x[x.rz], 3), ('deep_20plus_air_yards', x[x.deep], 4)):
        if len(sub) >= mn:
            d[key] = dict(targets=int(len(sub)), catches=int(sub.complete_pass.sum()), yards=int(sub.yards_gained.fillna(0).sum()),
                          td=int(sub.pass_touchdown.fillna(0).sum()), first_downs=int(sub.first_down_pass.fillna(0).sum()))
    if d: sit.setdefault(pid_, {}).update(d)
_ru = reg[(reg.rush_attempt == 1) & reg.rusher_player_id.notna() & (reg.qb_scramble != 1)].copy() if 'qb_scramble' in reg.columns else reg[(reg.rush_attempt == 1)]
for pid_, x in _ru.groupby('rusher_player_id'):
    d = {}
    rz_ = x[x.yardline_100 <= 20]; gl = x[x.yardline_100 <= 5]; sy = x[x.down.isin([3, 4]) & (x.ydstogo <= 2)]
    if len(rz_) >= 4: d['red_zone_carries'] = dict(carries=int(len(rz_)), td=int(rz_.rush_touchdown.fillna(0).sum()), yards=int(rz_.yards_gained.fillna(0).sum()))
    if len(gl) >= 3: d['goal_line_carries'] = dict(carries=int(len(gl)), td=int(gl.rush_touchdown.fillna(0).sum()))
    if len(sy) >= 3: d['short_yardage_3rd_4th_2_or_less'] = dict(carries=int(len(sy)), first_downs=int(sy.first_down_rush.fillna(0).sum()) + int(sy.rush_touchdown.fillna(0).sum()))
    if d: sit.setdefault(pid_, {}).update(d)


def streaks_for(rows, grp):
    rows = rows.sort_values(['season', 'week'])
    specs = {
        'QB': [('game_with_a_TD_pass', lambda r: r.passing_tds >= 1), ('300_yard_passing_games', lambda r: r.passing_yards >= 300), ('3_or_more_TD_passes', lambda r: r.passing_tds >= 3)],
        'RB': [('100_yard_rushing_games', lambda r: r.rushing_yards >= 100), ('games_with_a_rushing_TD', lambda r: r.rushing_tds >= 1), ('games_with_any_TD', lambda r: r.rushing_tds + r.receiving_tds >= 1)],
        'WR': [('100_yard_receiving_games', lambda r: r.receiving_yards >= 100), ('games_with_a_receiving_TD', lambda r: r.receiving_tds >= 1), ('5_or_more_catches', lambda r: r.receptions >= 5)],
        'DEF': [('games_with_a_sack', lambda r: r.def_sacks >= 1), ('games_with_an_interception', lambda r: r.def_interceptions >= 1)],
    }
    specs['TE'] = specs['WR']
    out = []
    recs = list(rows.itertuples())
    for name, fn in specs[grp]:
        hits = [bool(fn(r)) for r in recs]
        if not any(hits): continue
        cur = 0
        for h in reversed(hits):
            if h: cur += 1
            else: break
        best = run = 0
        for h in hits:
            run = run + 1 if h else 0
            best = max(best, run)
        this_yr = sum(1 for r, h in zip(recs, hits) if h and r.season == SEASON)
        out.append(dict(what=name, current_streak_in_games_played=cur, longest_in_history=best, games_this_season=this_yr, games_in_history=int(sum(hits)), of_games=len(hits)))
    return out


def highs_for(rows, grp):
    col = dict(QB='passing_yards', RB='rushing_yards', WR='receiving_yards', TE='receiving_yards', DEF='def_sacks')[grp]
    out = {}
    if rows.empty: return out
    def one(sub):
        x = sub.sort_values([col, 'season', 'week'], ascending=[False, False, False]).iloc[0]
        return dict(value=f(x[col], 1 if grp == 'DEF' else 0), vs=str(x.opponent_team), season=int(x.season), week=int(x.week))
    out['stat'] = col
    out['best_game_in_history'] = one(rows)
    cur = rows[rows.season == SEASON]
    if len(cur): out['best_game_this_season'] = one(cur)
    return out


players = {}
by_pid = {k: v for k, v in W.groupby('player_id')}
for pid in inc:
    grp = meta.loc[pid, 'grp']
    r = agg.loc[pid]
    rows = by_pid[pid]
    name = str(meta.loc[pid, 'player_display_name'])
    team = str(meta.loc[pid, 'team'])
    g_ = int(games_played[pid])
    pos = str(meta.loc[pid, 'position'])
    season = {'games': g_}
    adv = {}
    ranks = {}
    if grp == 'QB':
        season.update(completions=i(r.completions), attempts=i(r.attempts), comp_pct=f(r.completions / r.attempts * 100 if r.attempts else None, 1),
                      yards=i(r.passing_yards), ypa=f(r.passing_yards / r.attempts if r.attempts else None, 1), td=i(r.passing_tds), int=i(r.passing_interceptions),
                      sacked=i(r.sacks_suffered), passer_rating=f(passer_rating(r), 1), rush_yards=i(r.rushing_yards), rush_td=i(r.rushing_tds))
        if pid in qbm.index and qbm.n[pid] >= 20:
            adv = clean(dict(dropbacks=int(qbm.n[pid]), epa_per_dropback=f(qbm.epa[pid], 3), success_rate_pct=f(qbm.sr[pid] * 100, 1),
                             cpoe=f(cp.get(pid), 1), avg_air_yards=f(adot.get(pid), 1), win_prob_added=f(qbm.wpa[pid], 2),
                             sack_rate_pct=f(qbm.sacks[pid] / qbm.n[pid] * 100, 1), qb_hit_rate_pct=f(qbm.hits[pid] / qbm.n[pid] * 100, 1)))
            ranks = clean(dict(epa_per_dropback=rk('qb_epa', pid), cpoe=rk('qb_cpoe', pid), success_rate=rk('qb_sr', pid), yards=rk('qb_yds', pid), td=rk('qb_td', pid)))
            if ranks: ranks['_pool'] = '%d qualified QBs' % R['qb_epa'][1]
    elif grp == 'RB':
        season.update(carries=i(r.carries), yards=i(r.rushing_yards), ypc=f(r.rushing_yards / r.carries if r.carries else None, 1), td=i(r.rushing_tds),
                      targets=i(r.targets), receptions=i(r.receptions), rec_yards=i(r.receiving_yards), rec_td=i(r.receiving_tds))
        if pid in rbm.index and rbm.n[pid] >= 15:
            adv = clean(dict(rush_epa_per_att=f(rbm.epa[pid], 3), success_rate_pct=f(rbm.sr[pid] * 100, 1), explosive_run_rate_pct=f(rbm.expl[pid] * 100, 1)))
            ranks = clean(dict(rush_epa=rk('rb_epa', pid), success_rate=rk('rb_sr', pid), explosive_rate=rk('rb_expl', pid), yards=rk('rb_yds', pid)))
            if ranks: ranks['_pool'] = '%d qualified RBs' % R['rb_epa'][1]
    elif grp in ('WR', 'TE'):
        tt = team_tgt.get(team, 0)
        ta = team_air.get(team, 0)
        season.update(targets=i(r.targets), receptions=i(r.receptions), yards=i(r.receiving_yards), td=i(r.receiving_tds),
                      catch_pct=f(r.receptions / r.targets * 100 if r.targets else None, 1), yards_per_target=f(r.receiving_yards / r.targets if r.targets else None, 1),
                      yards_per_reception=f(r.receiving_yards / r.receptions if r.receptions else None, 1),
                      yac_per_reception=f(r.receiving_yards_after_catch / r.receptions if r.receptions else None, 1))
        if pid in rcm.index and rcm.n[pid] >= 10:
            adv = clean(dict(epa_per_target=f(rcm.epa[pid], 3), avg_depth_of_target=f(rcm.adot[pid], 1),
                             target_share_pct=f(r.targets / tt * 100 if tt else None, 1), air_yards_share_pct=f(r.receiving_air_yards / ta * 100 if ta else None, 1)))
            ranks = clean(dict(epa_per_target=rk('rc_epa', pid), yards_per_target=rk('rc_ypt', pid), yards=rk('rc_yds', pid), td=rk('rc_td', pid)))
            if ranks: ranks['_pool'] = '%d qualified WR/TE' % R['rc_epa'][1]
    else:
        season.update(tackles=i(r.tkl_total), sacks=f(r.def_sacks, 1), qb_hits=i(r.def_qb_hits), tackles_for_loss=i(r.def_tackles_for_loss), interceptions=i(r.def_interceptions),
                      pass_defended=i(r.def_pass_defended), forced_fumbles=i(r.def_fumbles_forced))
        ranks = clean(dict(sacks=rk('def_sacks', pid) if r.def_sacks > 0 else None, qb_hits=rk('def_hits', pid) if r.def_qb_hits > 0 else None,
                           interceptions=rk('def_ints', pid) if r.def_interceptions > 0 else None, tackles_for_loss=rk('def_tfl', pid) if r.def_tackles_for_loss > 0 else None))
        if ranks: ranks['_pool'] = 'among %d defenders in this dataset' % R['def_sacks'][1]
    # 2026 week-by-week
    weeks = []
    for x in r26[r26.player_id == pid].sort_values('week').itertuples():
        weeks.append(dict(week=int(x.week), opp=x.opponent_team, result=result_str(x.game_id, x.team), line=line(grp, x)))
    # seasons FIRST+
    seasons = []
    regs = rows[rows.season_type == 'REG']
    for s_, sr in regs.groupby('season'):
        d = sums(sr, grp)
        d['season'] = int(s_); d['games'] = int(len(sr)); d['team'] = str(sr.sort_values('week').team.iloc[-1])
        d['team_games'] = len(TEAM_WEEKS_EARLY.get((int(s_), d['team']), ()))
        seasons.append(d)
    seasons.sort(key=lambda x: x['season'])
    # all games baseline and vs opponent
    allg = dict(games=int(len(rows)), totals=sums(rows, grp))
    vs = {}
    for opp, orow in rows.groupby('opponent_team'):
        if opp not in TEAMS: continue
        recent = orow.sort_values(['season', 'week'], ascending=False).head(1 if grp == 'DEF' else 2)
        last = [clean(dict(season=int(x.season), week=int(x.week), playoff=True if str(x.season_type) != 'REG' else None, result=result_str(x.game_id, x.team), line=line(grp, x))) for x in recent.itertuples()]
        vs[opp] = dict(games=int(len(orow)), totals=sums(orow, grp), last=last)
    players[pid] = dict(id=pid, name=name, pos=pos, grp=grp, team=team, bio=bio(pid), season=season, advanced=adv, ranks=ranks, weeks=weeks, seasons=seasons, all=allg, vs=vs,
                        situational=sit.get(pid, {}), streaks=streaks_for(rows, grp), highs=highs_for(rows, grp))


# ---------------------------------------------------------------- injuries (weekly official reports)
# Keep this logic in step with lib/injuries.js (the live app's midweek refresh).
INJ_FIRST = max(FIRST, 2010)  # official weekly injury reports start in 2009; we use 2010 on
inj_frames = []
for y in range(INJ_FIRST, SEASON + 1):
    fp = D + 'injuries_%d.csv' % y
    if os.path.exists(fp):
        inj_frames.append(pd.read_csv(fp, low_memory=False))
injuries = {}
STATUS_OK = ('Out', 'Doubtful', 'Questionable')
if inj_frames:
    IJ = pd.concat(inj_frames, ignore_index=True)
    IJ = IJ[(IJ.game_type == 'REG') & IJ.gsis_id.notna()].copy()
    IJ['team'] = IJ.team.map(tm)
    prac = IJ.practice_status.fillna('').astype(str)
    IJ['prac'] = np.where(prac.str.contains('Did Not'), 'DNP', np.where(prac.str.contains('Limited'), 'Limited', ''))
    IJ = IJ[IJ.report_status.isin(STATUS_OK) | (IJ.prac != '')].copy()
    # weeks each team plays (the schedule, so byes drop out) and the last week it has actually played
    sched_weeks, team_weeks, last_played = {}, {}, {}
    for r in G[G.game_type == 'REG'].itertuples():
        for t_ in (tm(r.home_team), tm(r.away_team)):
            sched_weeks.setdefault((int(r.season), t_), set()).add(int(r.week))
    for r in played[played.game_type == 'REG'].itertuples():
        for t_ in (tm(r.home_team), tm(r.away_team)):
            team_weeks.setdefault((int(r.season), t_), set()).add(int(r.week))
            last_played[(int(r.season), t_)] = max(last_played.get((int(r.season), t_), 0), int(r.week))
    stat_weeks = {}
    for r in W[W.season_type == 'REG'][['player_id', 'season', 'week']].drop_duplicates().itertuples():
        stat_weeks.setdefault((r.player_id, int(r.season)), set()).add(int(r.week))
    skill = set(W.player_id)
    def inj_name(r):
        v = r.report_primary_injury
        if isinstance(v, str) and v.strip(): return v.strip()
        v = r.practice_primary_injury
        if isinstance(v, str) and v.strip(): return v.strip()
        return 'unspecified'
    by_p = {}
    for r in IJ.sort_values(['season', 'week']).itertuples():
        if int(r.week) not in sched_weeks.get((int(r.season), r.team), set()):
            continue   # report for a week the team has no game (bye)
        by_p.setdefault(r.gsis_id, []).append(r)
    for pid, rs in by_p.items():
        seas, up = {}, None
        for r in rs:
            s_, wk = int(r.season), int(r.week)
            if wk > last_played.get((s_, r.team), 0):
                # report for a game that has not been played yet: kept apart from the missed-game counts
                up = dict(week=wk, report=(r.report_status if r.report_status in STATUS_OK else None), injury=inj_name(r), practice=(r.prac or None))
                continue
            if r.report_status not in STATUS_OK: continue
            e = seas.setdefault(s_, dict(team=r.team, out=[], dq=[]))
            e['team'] = r.team
            played_wk = wk in stat_weeks.get((pid, s_), set())
            has_stats = pid in skill
            if r.report_status == 'Out':
                if played_wk: continue   # listed Out but has a stat line that week: skip
                e['out'].append([wk, inj_name(r)])
            else:
                e['dq'].append([wk, r.report_status[0], inj_name(r), (1 if played_wk else 0) if has_stats else None])
        seas = {k: v for k, v in seas.items() if v['out'] or v['dq']}
        if not seas and not up: continue
        last = rs[-1]
        rec = dict(n=str(last.full_name), pos=str(last.position), team=last.team, s=seas, sk=1 if pid in skill else 0)
        if up: rec['up'] = up
        injuries[pid] = rec
    tg = {}
    for (s_, t_), wk in team_weeks.items():
        tg.setdefault(str(s_), {})[t_] = len(wk)
    # newest report per team in the current season, which may be for the game still to come
    cur = IJ[IJ.season == SEASON]
    team_latest = {}
    if len(cur):
        order = {'Out': 0, 'Doubtful': 1, 'Questionable': 2}
        for t_, grp_ in cur.groupby('team'):
            wk = int(grp_.week.max())
            if wk not in sched_weeks.get((SEASON, t_), set()): continue
            sub = grp_[grp_.week == wk]
            rows_ = sorted(sub.itertuples(), key=lambda r: (order.get(r.report_status, 3), 0 if r.prac == 'DNP' else 1, str(r.position)))
            team_latest[t_] = dict(week=wk, upcoming=wk > last_played.get((SEASON, t_), 0),
                players=[[str(r.full_name), str(r.position), inj_name(r), r.report_status if r.report_status in STATUS_OK else None, r.prac or None] for r in rows_][:40])
    sw_cur = {pid_: sorted(stat_weeks[(pid_, SEASON)]) for pid_ in set(cur.gsis_id) if (pid_, SEASON) in stat_weeks}
    sched_cur = {t_: sorted(wk) for (s_, t_), wk in sched_weeks.items() if s_ == SEASON}
    lp_cur = {t_: w_ for (s_, t_), w_ in last_played.items() if s_ == SEASON}
    injuries = dict(players=injuries, team_games=tg, team_latest=team_latest, latest_report_week=int(cur.week.max()) if len(cur) else None,
                    sched_weeks=sched_cur, last_played=lp_cur, stat_weeks_cur=sw_cur, built=str(TODAY),
                    source='nflverse weekly injury reports (the official NFL game-status and practice reports, regular season, %d to %d)' % (INJ_FIRST, SEASON))
    print('injuries: %d players with report entries; latest report week %s' % (len(injuries['players']), injuries['latest_report_week']))

# ---------------------------------------------------------------- draft table
draft = []
for r in DP.itertuples():
    if int(r.season) < 1990: continue
    draft.append([int(r.season), int(r.round), int(r.pick), tm(r.team), '' if nan(r.pfr_player_name) else str(r.pfr_player_name), '' if nan(r.position) else str(r.position),
                  '' if nan(r.college) else str(r.college), i(r.allpro), i(r.probowls), i(r.car_av), 1 if i(r.hof) else 0])

# ---------------------------------------------------------------- game logs for the 2026 picker
logs = {}
Wr = W[(W.season == SEASON) & (W.season_type == 'REG')]
for g in g26.sort_values(['week', 'gameday']).itertuples():
    gp = reg[reg.game_id == g.game_id]
    pls = gp[gp.play_type.isin(['pass', 'run']) & gp.epa.notna()]
    stats = {}
    for t in (g.away_team, g.home_team):
        o = pls[pls.posteam == t]
        row = TWr[(TWr.game_id == g.game_id) & (TWr.team == t)]
        d = dict(epa_per_play=f(o.epa.mean(), 3), plays=int(len(o)), success_rate_pct=f(o.success.mean() * 100, 1))
        if len(row):
            rr = row.iloc[0]
            d.update(pass_yards=i(rr.passing_yards), rush_yards=i(rr.rushing_yards), sacks_taken=i(rr.sacks_suffered),
                     turnovers=i(rr.passing_interceptions + rr.sack_fumbles_lost + rr.rushing_fumbles_lost + rr.receiving_fumbles_lost))
        stats[t] = clean(d)
    gw = Wr[Wr.game_id == g.game_id]
    top = []
    for grp_, col, mn in (('QB', 'passing_yards', 10), ('RB', 'rushing_yards', 5), ('WR', 'receiving_yards', 0), ('TE', 'receiving_yards', 0)):
        sub = gw[gw.grp == grp_] if grp_ != 'WR' else gw[gw.grp.isin(['WR', 'TE'])]
        if grp_ == 'TE': continue
        if grp_ == 'QB': sub = sub[sub.attempts >= mn]
        if grp_ == 'RB': sub = sub[sub.carries >= mn]
        if len(sub):
            x = sub.sort_values(col, ascending=False).iloc[0]
            top.append(dict(player=str(x.player_display_name), team=x.team, line=line(x.grp, next(sub[sub.player_id == x.player_id].itertuples()))))
    dsub = gw[gw.grp == 'DEF']
    if len(dsub):
        dsub = dsub.assign(_k=dsub.def_sacks * 3 + dsub.def_interceptions * 3 + dsub.tkl_total * .2)
        x = dsub.sort_values('_k', ascending=False).iloc[0]
        top.append(dict(player=str(x.player_display_name), team=x.team, line=line('DEF', next(dsub[dsub.player_id == x.player_id].itertuples()))))
    sc = gp[(gp.touchdown == 1) | (gp.field_goal_result == 'made') | (gp.safety == 1)].sort_values('play_id')
    scoring = []
    for x in sc.itertuples():
        scoring.append(dict(qtr=int(x.qtr), clock=None if nan(x.time) else str(x.time), team=str(x.td_team) if not nan(x.td_team) else str(x.posteam), play=(str(x.desc) if not nan(x.desc) else '')[:150]))
    scoring = scoring[:14]
    sw = gp[gp.wpa.notna()].assign(_a=lambda d: d.wpa.abs()).sort_values('_a', ascending=False).head(3)
    swings = [dict(qtr=int(x.qtr), clock=None if nan(x.time) else str(x.time), team=str(x.posteam), win_prob_change_pct=f(x.wpa * 100, 1), play=(str(x.desc) if not nan(x.desc) else '')[:150]) for x in sw.itertuples()]
    logs[g.game_id] = clean(dict(id=g.game_id, week=int(g.week), date=str(g.gameday)[:10], away=tm(g.away_team), home=tm(g.home_team),
                                 away_score=int(g.away_score), home_score=int(g.home_score), overtime=bool(i(g.overtime)) if not nan(g.overtime) else False,
                                 away_qb=None if nan(g.away_qb_name) else str(g.away_qb_name), home_qb=None if nan(g.home_qb_name) else str(g.home_qb_name),
                                 away_coach=None if nan(g.away_coach) else str(g.away_coach), home_coach=None if nan(g.home_coach) else str(g.home_coach),
                                 stadium=None if nan(g.stadium) else str(g.stadium), roof=None if nan(g.roof) else str(g.roof),
                                 temp_f=None if nan(g.temp) else int(g.temp), wind_mph=None if nan(g.wind) else int(g.wind),
                                 team_stats=stats, top_performers=top, scoring_plays=scoring, biggest_swings=swings))

import sys as _sys
_sys.path.insert(0, HERE)
import build_extra
_games = [dict(game_type=g_[2], home=g_[6], away=g_[4], hs=g_[7], **{'as': g_[5]}) for g_ in games_table if g_[0] == SEASON]
extra = build_extra.build(D, SEASON, tm, TEAMS, _games, result_str, FIRST)
snap = dict(meta=dict(season=SEASON, through_week=int(g26.week.max()), built=str(TODAY), first_history_season=FIRST, injury_first_season=INJ_FIRST, team_history_season=HIST_FIRST,
                      source='nflverse (https://github.com/nflverse/nflverse-data), CC-BY 4.0'),
            teams=teams, divisions=divisions, players=players, pen_players=pen_players, pen_team_types=pen_team_types, pen_drawn_types=pen_drawn_types, draft=draft, games=games_table, games_hist=games_hist, games_ext=games_ext, model=model, injuries=injuries, extra=extra, qb_names=qb_names, coach_names=coach_names, logs=logs)
with open(OUT, 'w') as fh:
    json.dump(snap, fh, allow_nan=False, separators=(',', ':'))
import os
print('players', len(players), 'teams', len(teams), 'draft rows', len(draft), 'games', len(games_table), 'logs', len(logs))
print('bytes', os.path.getsize(OUT))

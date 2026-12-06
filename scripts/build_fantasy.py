#!/usr/bin/env python3
"""Builds data/fantasy.json: every player's weekly fantasy-relevant stat line (this season and last), team-defense (DST)
weeks, red-zone usage from play-by-play, snap shares, and the remaining schedule. Scoring is applied later in the app so
PPR / Half PPR / Standard and custom rules all work from the same raw numbers.
Usage: build_fantasy.py RAW_DIR OUT_JSON SEASON"""
import sys, os, json, math
import pandas as pd, numpy as np
raw, out, season = sys.argv[1], sys.argv[2], int(sys.argv[3])
def rd(n, **k): return pd.read_csv(os.path.join(raw, n), low_memory=False, **k)
def S(x): return '' if (x is None or (isinstance(x, float) and x != x)) else str(x)
def col(d, c): return pd.to_numeric(d[c], errors='coerce').fillna(0) if c in d else pd.Series(0, index=d.index)

COLS = ['pa','pc','py','ptd','pint','p1d','p2pt','pair','psk','p40','ca','ry','rtd','r1d','r2pt','r40','tgt','rec','rey','retd','re1d','re2pt','re40','reair','reyac','fl','kr','pr','sttd',
        'g0','g20','g30','g40','g50','g60','fm','xp','xpm','solo','ast','tfl','sk','qbh','di','pd','ff','fr','dtd','sf','blk','ts','ays','wopr','epa','sn','dsn','rzc','glc','rzt','rzt10','rzpa']
def lines(d):
    o = pd.DataFrame(index=d.index)
    m = dict(pa='attempts',pc='completions',py='passing_yards',ptd='passing_tds',pint='passing_interceptions',p1d='passing_first_downs',p2pt='passing_2pt_conversions',pair='passing_air_yards',psk='sacks_suffered',p40='passing_40',
        ca='carries',ry='rushing_yards',rtd='rushing_tds',r1d='rushing_first_downs',r2pt='rushing_2pt_conversions',r40='rushing_40',tgt='targets',rec='receptions',rey='receiving_yards',retd='receiving_tds',re1d='receiving_first_downs',re2pt='receiving_2pt_conversions',re40='receiving_40',reair='receiving_air_yards',reyac='receiving_yards_after_catch',
        kr='kickoff_return_yards',pr='punt_return_yards',sttd='special_teams_tds',g0='fg_made_0_19',g20='fg_made_20_29',g30='fg_made_30_39',g40='fg_made_40_49',g50='fg_made_50_59',g60='fg_made_60_',fm='fg_missed',xp='pat_made',xpm='pat_missed',
        solo='def_tackles_solo',ast='def_tackle_assists',tfl='def_tackles_for_loss',sk='def_sacks',qbh='def_qb_hits',di='def_interceptions',pd='def_pass_defended',ff='def_fumbles_forced',fr='fumble_recovery_opp',dtd='def_tds',sf='def_safeties')
    for k, c in m.items(): o[k] = col(d, c)
    o['fl'] = col(d,'sack_fumbles_lost') + col(d,'rushing_fumbles_lost') + col(d,'receiving_fumbles_lost')
    o['blk'] = col(d,'def_fg_blocks') + col(d,'def_punt_blocks') + col(d,'def_pat_blocks')
    o['ts'] = col(d,'target_share'); o['ays'] = col(d,'air_yards_share'); o['wopr'] = col(d,'wopr')
    o['epa'] = col(d,'passing_epa') + col(d,'rushing_epa') + col(d,'receiving_epa')
    return o

def load_year(y):
    d = rd('stats_player_week_%d.csv' % y)
    d = d[d.season_type == 'REG'].copy()
    return d, lines(d)

# ---- 2026 player weeks
d, L = load_year(season)
# snap shares (pfr ids -> gsis ids through the roster file)
L['sn'] = 0.0; L['dsn'] = 0.0
try:
    ro = rd('roster_%d.csv' % season, usecols=['gsis_id','pfr_id']).dropna(); m = dict(zip(ro.pfr_id, ro.gsis_id))
    sc = rd('snap_counts_%d.csv' % season); sc = sc[sc.game_type == 'REG']; sc['gid'] = sc.pfr_player_id.map(m); sc = sc.dropna(subset=['gid'])
    sn = sc.groupby(['gid','week']).agg(o=('offense_pct','max'), dd=('defense_pct','max'))
    key = list(zip(d.player_id, d.week.astype(int)))
    L['sn'] = [round(float(sn.o.get(k, 0)), 2) for k in key]; L['dsn'] = [round(float(sn.dd.get(k, 0)), 2) for k in key]
except Exception as e: print('snap counts skipped:', e)
# red zone usage from play-by-play
L['rzc'] = 0; L['glc'] = 0; L['rzt'] = 0; L['rzt10'] = 0; L['rzpa'] = 0
try:
    p = rd('play_by_play_%d.csv' % season, usecols=['week','yardline_100','play_type','rusher_player_id','receiver_player_id','passer_player_id','rush_attempt','pass_attempt','sack'])
    p = p[(p.yardline_100 <= 20)]
    def cnt(df, idcol, cond): return df[cond & df[idcol].notna()].groupby([idcol,'week']).size()
    rzc = cnt(p,'rusher_player_id',(p.rush_attempt==1)); glc = cnt(p,'rusher_player_id',(p.rush_attempt==1)&(p.yardline_100<=5))
    rzt = cnt(p,'receiver_player_id',(p.pass_attempt==1)); rzt10 = cnt(p,'receiver_player_id',(p.pass_attempt==1)&(p.yardline_100<=10))
    rzpa = cnt(p,'passer_player_id',(p.pass_attempt==1))
    key = list(zip(d.player_id, d.week.astype(int)))
    for name, s in (('rzc',rzc),('glc',glc),('rzt',rzt),('rzt10',rzt10),('rzpa',rzpa)): L[name] = [int(s.get(k, 0)) for k in key]
except Exception as e: print('red zone skipped:', e)

def pack(d, L):
    pl = {}
    for i, r in enumerate(d.itertuples(index=False)):
        if not isinstance(r.player_id, str): continue
        vals = L.iloc[i]
        if not any(float(np.nan_to_num(vals[c])) != 0 for c in COLS if c not in ('sn','dsn','epa','ts','ays','wopr')): continue
        o = pl.setdefault(r.player_id, dict(n=S(r.player_display_name), p=S(r.position), t=S(r.team), g=[]))
        o['t'] = S(r.team) or o['t']; o['p'] = S(r.position) or o['p']
        row = [int(r.week), S(r.opponent_team), S(r.team)]
        for c in COLS:
            v = float(vals[c])
            if v != v or v in (float('inf'), float('-inf')): v = 0.0
            row.append(int(v) if v == int(v) else round(v, 2))
        o['g'].append(row)
    return pl
players = pack(d, L)
print('players:', len(players))

# ---- last season (only players who also appear this season)
prev = {}
try:
    d2, L2 = load_year(season - 1)
    for c in ('sn','dsn','rzc','glc','rzt','rzt10','rzpa'): L2[c] = 0
    pp = pack(d2, L2)
    for k, v in pp.items():
        if k in players: prev[k] = dict(t=v['t'], g=v['g'])
    print('prev players:', len(prev))
except Exception as e: print('prev season skipped:', e)

# ---- team defense / special teams per week
t = rd('stats_team_week_%d.csv' % season); t = t[t.season_type == 'REG']
g = rd('games.csv'); g = g[(g.season == season) & (g.game_type == 'REG')]
score = {}; sched = {}; through = 0
for r in g.itertuples(index=False):
    played = not (isinstance(r.home_score, float) and math.isnan(r.home_score))
    if played:
        score[(r.week, r.home_team)] = (int(r.home_score), int(r.away_score)); score[(r.week, r.away_team)] = (int(r.away_score), int(r.home_score)); through = max(through, int(r.week))
    else:
        sched.setdefault(r.home_team, []).append([int(r.week), r.away_team, 'H']); sched.setdefault(r.away_team, []).append([int(r.week), r.home_team, 'A'])
T = t.set_index(['team','week'])
dst = {}
for r in t.itertuples(index=False):
    tm, wk, opp = r.team, int(r.week), r.opponent_team
    if (wk, tm) not in score or (wk, opp) not in score: continue
    own, theirs = score[(wk, tm)]
    try: orow = T.loc[(opp, wk)]
    except KeyError: continue
    if isinstance(orow, pd.DataFrame): orow = orow.iloc[0]
    odtd = float(orow.get('def_tds', 0) or 0) + float(orow.get('special_teams_tds', 0) or 0)
    pa_adj = max(0, theirs - int(6 * odtd))
    ya = float(orow.get('passing_yards', 0) or 0) + float(orow.get('rushing_yards', 0) or 0)
    dtd = float(getattr(r, 'def_tds', 0) or 0) + float(getattr(r, 'special_teams_tds', 0) or 0)
    blk = sum(float(getattr(r, c, 0) or 0) for c in ('def_fg_blocks','def_punt_blocks','def_pat_blocks'))
    dst.setdefault(tm, []).append([wk, opp, int(r.def_sacks or 0), int(r.def_interceptions or 0), int(r.fumble_recovery_opp or 0), int(dtd), int(r.def_safeties or 0), int(blk), int(pa_adj), int(theirs), int(round(ya)), int(r.def_tackles_for_loss or 0), int(r.def_qb_hits or 0)])
DCOLS = ['week','opp','sk','int','fr','td','sf','blk','pa','pa_raw','ya','tfl','qbh']
for k in sched: sched[k].sort()
doc = dict(season=season, through_week=through, cols=COLS, dcols=DCOLS, players=players, prev=prev, dst=dst, sched=sched)
def clean(o, path=''):
    if isinstance(o, float) and (o != o or o in (float('inf'), float('-inf'))): print('bad number at', path); return 0
    if isinstance(o, dict): return {k: clean(v, path + '/' + str(k)) for k, v in o.items()}
    if isinstance(o, list): return [clean(v, path + '[]') for v in o]
    return o
doc = clean(doc)
for k, v in doc.items():
    try: json.dumps(v, allow_nan=False)
    except Exception as e:
        print('problem in', k, str(e)[:60])
        if k in ('players','prev'):
            for pid, pv in v.items():
                for row in pv['g']:
                    for x in row:
                        if isinstance(x, float) and x != x: print('NaN', pid, pv['n'] if 'n' in pv else '', type(x), row[:3]); raise SystemExit
json.dump(doc, open(out, 'w'), separators=(',', ':'), allow_nan=False)
print('wrote', out, os.path.getsize(out) // 1024, 'KB; teams with DST:', len(dst))

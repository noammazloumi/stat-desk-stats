#!/usr/bin/env python3
"""Adds last season's totals for players who have no current-season stats (rookies' first year, backups,
new arrivals) to data/snapshot.json under "prior". Usage: build_prior.py RAW_DIR SNAPSHOT_JSON SEASON"""
import sys, os, json
import pandas as pd
raw, snap_path, season = sys.argv[1], sys.argv[2], int(sys.argv[3])
f = os.path.join(raw, 'stats_player_week_%d.csv' % (season - 1))
if not os.path.exists(f):
    print('prior step skipped: no', f); sys.exit(0)
snap = json.load(open(snap_path))
have = set(snap.get('players', {}).keys())
d = pd.read_csv(f, low_memory=False)
d = d[(d.season_type == 'REG') & d.player_id.notna() & ~d.player_id.astype(str).isin(have)]
cols = ['completions','attempts','passing_yards','passing_tds','passing_interceptions','carries','rushing_yards','rushing_tds','receptions','targets','receiving_yards','receiving_tds',
        'def_tackles_solo','def_tackles_with_assist','def_tackles_for_loss','def_sacks','def_qb_hits','def_interceptions','def_pass_defended','def_fumbles_forced','def_tds','fg_made','fg_att','pat_made']
for c in cols:
    if c not in d: d[c] = 0
d[cols] = d[cols].fillna(0)
out = {}
for pid, g in d.groupby('player_id'):
    g = g.sort_values('week'); last = g.iloc[-1]
    t = {c: float(g[c].sum()) for c in cols}
    pos = str(last.position)
    s = {}
    if pos == 'QB' and t['attempts'] > 0:
        s = {'Passing yards': t['passing_yards'], 'Passing TD': t['passing_tds'], 'Interceptions': t['passing_interceptions'], 'Rushing yards': t['rushing_yards']}
    elif pos in ('RB', 'FB'):
        s = {'Carries': t['carries'], 'Rushing yards': t['rushing_yards'], 'Rushing TD': t['rushing_tds'], 'Receptions': t['receptions'], 'Receiving yards': t['receiving_yards']}
    elif pos in ('WR', 'TE'):
        s = {'Receptions': t['receptions'], 'Targets': t['targets'], 'Receiving yards': t['receiving_yards'], 'Receiving TD': t['receiving_tds']}
    elif pos == 'K':
        s = {'Field goals': '%d of %d' % (t['fg_made'], t['fg_att']), 'Extra points': t['pat_made']}
    else:
        s = {'Tackles': t['def_tackles_solo'] + t['def_tackles_with_assist'], 'Sacks': t['def_sacks'], 'Tackles for loss': t['def_tackles_for_loss'], 'Interceptions': t['def_interceptions'], 'Passes defended': t['def_pass_defended'], 'Forced fumbles': t['def_fumbles_forced']}
    s = {k: (int(v) if isinstance(v, float) and v == int(v) else (round(v, 1) if isinstance(v, float) else v)) for k, v in s.items() if v not in (0, 0.0)}
    if not s: continue
    out[str(pid)] = {'n': str(last.player_display_name), 't': str(last.team), 'p': pos, 'y': season - 1, 'g': int(len(g)), 's': s}
snap['prior'] = out
json.dump(snap, open(snap_path, 'w'), separators=(',', ':'))
print('prior-season stats added for', len(out), 'players who have none this season')

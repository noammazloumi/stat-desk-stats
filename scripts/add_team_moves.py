#!/usr/bin/env python3
"""Adds season_moves (players who played for two or more teams this season, with the week they switched)
and a compact roster list to data/snapshot.json. Usage: add_team_moves.py RAW_DIR SNAPSHOT SEASON"""
import sys, os, json, csv
raw, snap_path, season = sys.argv[1], sys.argv[2], int(sys.argv[3])
snap = json.load(open(snap_path))
f = os.path.join(raw, 'stats_player_week_%d.csv' % season)
moves = []
if os.path.exists(f):
    import pandas as pd
    d = pd.read_csv(f, usecols=lambda c: c in ('player_id', 'player_display_name', 'team', 'week', 'season_type'))
    d = d[d.season_type == 'REG'].sort_values(['player_id', 'week'])
    for pid, g in d.groupby('player_id'):
        teams = list(g.team)
        if len(set(teams)) < 2: continue
        legs = []
        for w, t in zip(g.week, g.team):
            if not legs or legs[-1][0] != t: legs.append([t, int(w), int(w)])
            else: legs[-1][2] = int(w)
        for a, b in zip(legs, legs[1:]):
            moves.append(dict(id=pid, n=g.player_display_name.iloc[0], f=a[0], t=b[0], w=b[1]))
    print('season moves:', len(moves))
snap['season_moves'] = moves
r = os.path.join(raw, 'roster_%d.csv' % season)
if os.path.exists(r):
    best = {}
    for x in csv.DictReader(open(r, encoding='utf-8')):
        if not x['gsis_id'] or int(x['season'] or 0) != season: continue
        w = int(x['week'] or 0)
        if x['gsis_id'] in best and best[x['gsis_id']]['w'] > w: continue
        try: jn = int(float(x['jersey_number']))
        except Exception: jn = None
        try: ye = int(float(x['years_exp']))
        except Exception: ye = None
        best[x['gsis_id']] = dict(id=x['gsis_id'], n=x['full_name'], t=x['team'], p=x['position'], j=jn, s=x['status'], c=x['college'], e=x['espn_id'], x=ye, w=w)
    snap['roster'] = list(best.values())
    print('roster rows:', len(snap['roster']))
json.dump(snap, open(snap_path, 'w'), separators=(',', ':'))

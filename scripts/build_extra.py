#!/usr/bin/env python3
"""Extra stat tables for the Stat Desk snapshot: team situational and special-teams stats (from play-by-play),
league leaders and records (single game, season, career since the first stored season) for every position including kickers,
punters and returners, specialist player lines, and snap counts plus PFR advanced stats for this season.
Called by build_snapshot.py; needs only the raw nflverse files in D."""
import os, re, math
import numpy as np
import pandas as pd


def nz(x):
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else x


def rnd(x, d=1):
    x = nz(x)
    return None if x is None else round(float(x), d)


# ------------------------------------------------------------------------------------------------ team stats
def team_stats(D, SEASON, tm, TEAMS, games):
    pbp_path = D + 'play_by_play_%d.csv' % SEASON
    if not os.path.exists(pbp_path):
        return {}
    want = ['game_id', 'week', 'season_type', 'posteam', 'defteam', 'home_team', 'away_team', 'play_type', 'qtr', 'down', 'ydstogo', 'yardline_100',
            'yards_gained', 'epa', 'success', 'sack', 'interception', 'fumble_lost', 'touchdown', 'td_team', 'field_goal_result', 'kick_distance',
            'touchback', 'return_yards', 'return_team', 'return_touchdown', 'third_down_converted', 'third_down_failed', 'fourth_down_converted',
            'fourth_down_failed', 'half_seconds_remaining', 'wp', 'fixed_drive', 'fixed_drive_result', 'drive_play_count', 'drive_time_of_possession',
            'drive_start_yard_line', 'qb_hit', 'extra_point_result', 'pass_oe', 'two_point_conv_result', 'punt_blocked', 'punt_inside_twenty',
            'kickoff_attempt', 'punt_attempt', 'field_goal_attempt', 'safety', 'complete_pass', 'air_yards']
    hdr = pd.read_csv(pbp_path, nrows=0).columns
    P = pd.read_csv(pbp_path, usecols=[c for c in want if c in hdr], low_memory=False)
    P = P[P.season_type == 'REG'].copy()
    for c in ['posteam', 'defteam', 'td_team', 'return_team']:
        if c in P: P[c] = P[c].map(lambda v: tm(v) if isinstance(v, str) else None)
    gp = {}
    for g in games:
        if g['game_type'] != 'REG': continue
        for t in (g['home'], g['away']): gp[t] = gp.get(t, 0) + 1
    pts_for = {t: 0 for t in gp}; pts_ag = {t: 0 for t in gp}
    for g in games:
        if g['game_type'] != 'REG': continue
        pts_for[g['home']] += g['hs']; pts_ag[g['home']] += g['as']; pts_for[g['away']] += g['as']; pts_ag[g['away']] += g['hs']
    teams = sorted(gp)
    M = {}   # id -> dict(label, group, side, hb, fmt, explain, values)

    def add(mid, label, group, hb, values, fmt='num', explain='', side=None, note=None):
        vals = {t: v for t, v in values.items() if t in gp and nz(v) is not None}
        if len(vals) < 20: return
        order = sorted(vals, key=lambda t: vals[t], reverse=hb)
        ranks, last, lr = {}, None, 0
        for i, t in enumerate(order):
            if vals[t] != last: lr = i + 1; last = vals[t]
            ranks[t] = lr
        M[mid] = dict(label=label, group=group, hb=hb, fmt=fmt, explain=explain, note=note, values={t: rnd(v, 3 if fmt == 'epa' else 1) for t, v in vals.items()}, ranks=ranks)

    def by(df, key, fn):
        return {t: fn(g) for t, g in df.groupby(key) if t in gp}

    OP = P[P.play_type.isin(['pass', 'run']) & P.posteam.notna()]
    for side, key, sfx, hbo in (('off', 'posteam', '', True), ('def', 'defteam', ' allowed', False)):
        tag = side
        pg = lambda s: {t: v / gp[t] for t, v in s.items() if t in gp}
        # ---- scoring and efficiency
        if side == 'off':
            add('ppg', 'Points per game', 'Scoring', True, {t: pts_for[t] / gp[t] for t in gp}, explain='Average points scored per regular-season game.')
        else:
            add('ppg_allowed', 'Points allowed per game', 'Scoring', False, {t: pts_ag[t] / gp[t] for t in gp}, explain='Average points given up per game; lower is better.')
        add('ypp_' + tag, 'Yards per play' + sfx, 'Efficiency', hbo, by(OP, key, lambda g: g.yards_gained.mean()), explain='Average yards gained on each pass or run play.' + ('' if hbo else ' Lower is better for a defense.'))
        add('epa_' + tag, 'EPA per play' + sfx, 'Efficiency', hbo, by(OP, key, lambda g: g.epa.mean()), fmt='epa', explain='Expected points added per play: how many points a play adds on average. Above zero helps the offense; for a defense, below zero is better.')
        add('pass_epa_' + tag, 'Pass EPA per play' + sfx, 'Efficiency', hbo, by(OP[OP.play_type == 'pass'], key, lambda g: g.epa.mean()), fmt='epa', explain='Expected points added per pass play, sacks included.')
        add('rush_epa_' + tag, 'Rush EPA per play' + sfx, 'Efficiency', hbo, by(OP[OP.play_type == 'run'], key, lambda g: g.epa.mean()), fmt='epa', explain='Expected points added per run play.')
        add('success_' + tag, 'Success rate' + sfx, 'Efficiency', hbo, by(OP, key, lambda g: g.success.mean() * 100), fmt='pct', explain='Share of plays that gain enough yardage to keep the offense on schedule for a first down.')
        # ---- explosive, sacks, pressure
        add('expl_pass_' + tag, 'Explosive pass rate (20+ yards)' + sfx, 'Big plays', hbo, by(OP[OP.play_type == 'pass'], key, lambda g: (g.yards_gained >= 20).mean() * 100), fmt='pct', explain='Share of pass plays that gain 20 or more yards.')
        add('expl_run_' + tag, 'Explosive run rate (10+ yards)' + sfx, 'Big plays', hbo, by(OP[OP.play_type == 'run'], key, lambda g: (g.yards_gained >= 10).mean() * 100), fmt='pct', explain='Share of run plays that gain 10 or more yards.')
        sk = by(OP[OP.play_type == 'pass'], key, lambda g: g['sack'].mean() * 100)
        add('sack_rate_' + tag, 'Sack rate' + (' (offense, lower is better)' if side == 'off' else ' (defense)'), 'Pass rush' if side == 'def' else 'Pass protection', side == 'def', sk, fmt='pct', explain='Sacks as a share of pass plays (dropbacks).')
        if 'qb_hit' in OP:
            add('qb_hit_rate_' + tag, 'QB hit rate' + (' taken' if side == 'off' else ' (defense)'), 'Pass rush' if side == 'def' else 'Pass protection', side == 'def', by(OP[OP.play_type == 'pass'], key, lambda g: g.qb_hit.mean() * 100), fmt='pct', explain='Share of pass plays where the quarterback was hit, sacks included.')
        # ---- situational downs
        d3 = P[(P.down == 3) & P.posteam.notna() & (P.third_down_converted.fillna(0) + P.third_down_failed.fillna(0) > 0)]
        add('third_' + tag, 'Third-down conversion rate' + sfx, 'Situational', hbo, by(d3, key, lambda g: g.third_down_converted.sum() / len(g) * 100), fmt='pct', explain='Share of third downs that end in a first down or touchdown.')
        d4 = P[(P.down == 4) & P.posteam.notna() & (P.fourth_down_converted.fillna(0) + P.fourth_down_failed.fillna(0) > 0)]
        add('fourth_pct_' + tag, 'Fourth-down conversion rate' + sfx, 'Situational', hbo, by(d4, key, lambda g: g.fourth_down_converted.sum() / len(g) * 100), fmt='pct', explain='Share of fourth-down attempts (went for it) that convert.')
        if side == 'off':
            add('fourth_att', 'Fourth-down attempts per game', 'Situational', True, pg(by(d4, key, len)), explain='Times the team went for it on fourth down, per game.')
        # ---- turnovers
        ints = OP[(OP.play_type == 'pass') & (OP.interception == 1)]
        fl = OP[OP.fumble_lost == 1]
        if side == 'off':
            gv = {t: (ints[ints.posteam == t].shape[0] + fl[fl.posteam == t].shape[0]) for t in gp}
            tk = {t: (ints[ints.defteam == t].shape[0] + fl[fl.defteam == t].shape[0]) for t in gp}
            add('giveaways', 'Giveaways', 'Turnovers', False, gv, fmt='int', explain='Interceptions thrown plus fumbles lost on offense; fewer is better.')
            add('takeaways', 'Takeaways', 'Turnovers', True, tk, fmt='int', explain='Interceptions plus fumble recoveries by the defense.')
            add('turnover_margin', 'Turnover margin', 'Turnovers', True, {t: tk[t] - gv[t] for t in gp}, fmt='int', explain='Takeaways minus giveaways; above zero means the team wins the turnover battle.')
            add('int_thrown', 'Interceptions thrown', 'Turnovers', False, {t: ints[ints.posteam == t].shape[0] for t in gp}, fmt='int', explain='Passes intercepted by the opponent.')
            add('fumbles_lost', 'Fumbles lost', 'Turnovers', False, {t: fl[fl.posteam == t].shape[0] for t in gp}, fmt='int', explain='Fumbles the opponent recovered.')
            add('int_made', 'Interceptions (defense)', 'Turnovers', True, {t: ints[ints.defteam == t].shape[0] for t in gp}, fmt='int', explain='Passes the defense intercepted.')
        # ---- pass rate
        if side == 'off':
            add('pass_rate', 'Pass rate', 'Play calling', True, by(OP, key, lambda g: (g.play_type == 'pass').mean() * 100), fmt='pct', explain='Share of offensive plays that are passes (sacks count as passes).', note='ranked high to low')
            neu = OP[OP.down.isin([1, 2]) & OP.wp.between(0.2, 0.8) & (OP.half_seconds_remaining > 120)]
            add('neutral_pass_rate', 'Neutral-situation pass rate', 'Play calling', True, by(neu, key, lambda g: (g.play_type == 'pass').mean() * 100), fmt='pct', explain='Pass rate on first and second down when the game is close (win probability 20 to 80 percent) and outside the last two minutes of a half.', note='ranked high to low')
            if 'pass_oe' in OP:
                add('pass_oe', 'Pass rate over expected', 'Play calling', True, by(OP, key, lambda g: g.pass_oe.mean()), fmt='pct', explain='How much more often the team passes than a typical team would in the same situations, in percentage points.', note='ranked high to low')
            add('plays_pg', 'Plays per game', 'Pace', True, pg(by(OP, key, len)), explain='Offensive pass and run plays per game.')

    # ---- drives
    D_ = P[P.fixed_drive.notna() & P.posteam.notna()]
    first = D_.groupby(['game_id', 'fixed_drive', 'posteam']).agg(res=('fixed_drive_result', 'first'), plays=('drive_play_count', 'first'),
        rz=('yardline_100', lambda s: (s <= 20).any()), top=('drive_time_of_possession', 'first'), start=('drive_start_yard_line', 'first'),
        defteam=('defteam', 'first')).reset_index()
    first = first[first.res.notna()]

    def mmss(v):
        if not isinstance(v, str) or ':' not in v: return np.nan
        a, b = v.split(':'); return int(a) * 60 + int(b)
    first['sec'] = first.top.map(mmss)
    def ystart(row):
        v = row.start
        if not isinstance(v, str): return np.nan
        m = re.match(r'([A-Z]+) (\d+)', v)
        if not m: return np.nan
        t, n = tm(m.group(1)), int(m.group(2))
        return n if t == row.posteam else 100 - n
    first['ys'] = first.apply(ystart, axis=1)
    for side, key, sfx, hbo in (('off', 'posteam', '', True), ('def', 'defteam', ' allowed', False)):
        tag = side
        add('td_drive_' + tag, 'Touchdown drive rate' + sfx, 'Drives', hbo, by(first, key, lambda g: (g.res == 'Touchdown').mean() * 100), fmt='pct', explain='Share of drives that end in a touchdown.')
        add('score_drive_' + tag, 'Scoring drive rate' + sfx, 'Drives', hbo, by(first, key, lambda g: g.res.isin(['Touchdown', 'Field goal']).mean() * 100), fmt='pct', explain='Share of drives that end in a touchdown or field goal.')
        add('three_out_' + tag, 'Three-and-out rate' if side == 'off' else 'Opponent three-and-out rate (forced by the defense)', 'Drives', not hbo, by(first, key, lambda g: ((g.plays <= 3) & (g.res == 'Punt')).mean() * 100), fmt='pct', explain='Share of drives that end in a punt after three plays or fewer. For an offense lower is better; for a defense, forcing more is better.')
        rz = first[first.rz]
        add('rz_trips_' + tag, 'Red zone trips per game' + sfx, 'Red zone', hbo, {t: v / gp[t] for t, v in by(rz, key, len).items()}, explain='Drives that reached the opponent 20-yard line, per game.')
        add('rz_td_' + tag, 'Red zone touchdown rate' + sfx, 'Red zone', hbo, by(rz, key, lambda g: (g.res == 'Touchdown').mean() * 100), fmt='pct', explain='Share of red zone drives (inside the 20) that end in a touchdown rather than a field goal or nothing.')
        rzs = by(rz, key, lambda g: g.res.isin(['Touchdown', 'Field goal']).mean() * 100)
        add('rz_score_' + tag, 'Red zone scoring rate' + sfx, 'Red zone', hbo, rzs, fmt='pct', explain='Share of red zone drives that end in any score.')
    top = first[first.sec.notna()]
    add('top_pg', 'Time of possession per game (minutes)', 'Pace', True, {t: top[top.posteam == t].sec.sum() / gp[t] / 60 for t in gp}, explain='Average minutes the offense holds the ball per game.')
    add('start_yd', 'Average drive start (yards from own goal line)', 'Drives', True, by(first, 'posteam', lambda g: g.ys.mean()), explain='Where drives begin on average, as yards from the team\'s own goal line; higher is better field position.')

    # ---- scoring by quarter (estimated from scoring plays) and halves
    ev = []
    for r in P[P.touchdown == 1].itertuples():
        if isinstance(r.td_team, str): ev.append((r.game_id, r.td_team, int(r.qtr), 6))
    for r in P[P.field_goal_result == 'made'].itertuples(): ev.append((r.game_id, r.posteam, int(r.qtr), 3))
    for r in P[P.extra_point_result == 'good'].itertuples(): ev.append((r.game_id, r.posteam, int(r.qtr), 1))
    for r in P[P.two_point_conv_result == 'success'].itertuples(): ev.append((r.game_id, r.posteam, int(r.qtr), 2))
    for r in P[P.safety == 1].itertuples(): ev.append((r.game_id, r.defteam, int(r.qtr), 2))
    E = pd.DataFrame(ev, columns=['game_id', 'team', 'qtr', 'pts'])
    opp = {}
    for gid, g in P.dropna(subset=['posteam', 'defteam']).groupby('game_id'):
        ts = set(g.posteam) | set(g.defteam)
        if len(ts) == 2:
            a, b = sorted(ts); opp[(gid, a)] = b; opp[(gid, b)] = a
    E['opp'] = [opp.get((g, t)) for g, t in zip(E.game_id, E.team)]
    for q, nm_ in ((1, '1st'), (2, '2nd'), (3, '3rd'), (4, '4th')):
        s = E[E.qtr == q]
        add('pts_q%d' % q, 'Points per game in the %s quarter' % nm_, 'Scoring by quarter', True, {t: s[s.team == t].pts.sum() / gp[t] for t in gp}, explain='Average points scored in that quarter, counting touchdowns, field goals, extra points and safeties.')
        add('pts_q%d_ag' % q, 'Points allowed per game in the %s quarter' % nm_, 'Scoring by quarter', False, {t: s[s.opp == t].pts.sum() / gp[t] for t in gp}, explain='Average points given up in that quarter; lower is better.')
    h1, h2 = E[E.qtr <= 2], E[E.qtr >= 3]
    add('pts_h1', 'First-half points per game', 'Scoring by quarter', True, {t: h1[h1.team == t].pts.sum() / gp[t] for t in gp}, explain='Average points scored in the first half.')
    add('pts_h2', 'Second-half points per game', 'Scoring by quarter', True, {t: h2[h2.team == t].pts.sum() / gp[t] for t in gp}, explain='Average points scored in the second half, overtime included.')
    add('pts_h1_ag', 'First-half points allowed per game', 'Scoring by quarter', False, {t: h1[h1.opp == t].pts.sum() / gp[t] for t in gp}, explain='Average points given up in the first half.')
    add('pts_h2_ag', 'Second-half points allowed per game', 'Scoring by quarter', False, {t: h2[h2.opp == t].pts.sum() / gp[t] for t in gp}, explain='Average points given up in the second half, overtime included.')
    # sanity: scoring plays vs game scores
    chk = E.groupby('team').pts.sum()
    diff = max(abs(chk.get(t, 0) - pts_for[t]) for t in gp)
    print('team stats: quarter points vs final scores, largest team gap %d points' % diff)

    # ---- special teams
    FG = P[P.field_goal_attempt == 1]
    fgm = FG[FG.field_goal_result == 'made']
    add('fg_pct', 'Field goal percentage', 'Special teams', True, by(FG, 'posteam', lambda g: (g.field_goal_result == 'made').mean() * 100), fmt='pct', explain='Field goals made divided by attempts, blocked kicks counted as misses.')
    add('fg_att_pg', 'Field goal attempts per game', 'Special teams', True, {t: v / gp[t] for t, v in by(FG, 'posteam', len).items()}, explain='Field goal attempts per game.')
    f50 = FG[FG.kick_distance >= 50]
    add('fg50_made', 'Field goals made from 50+ yards', 'Special teams', True, {t: int((f50[f50.posteam == t].field_goal_result == 'made').sum()) for t in gp}, fmt='int', explain='Made field goals of 50 yards or longer.')
    add('fg_long', 'Longest field goal made (yards)', 'Special teams', True, by(fgm, 'posteam', lambda g: g.kick_distance.max()), fmt='int', explain='Longest field goal made this season.')
    add('fg_blocked_ag', 'Field goals blocked against', 'Special teams', False, {t: int(((FG.posteam == t) & (FG.field_goal_result == 'blocked')).sum()) for t in gp}, fmt='int', explain='Own field goal attempts that the opponent blocked.')
    add('fg_blocked_for', 'Field goals blocked by the defense', 'Special teams', True, {t: int(((FG.defteam == t) & (FG.field_goal_result == 'blocked')).sum()) for t in gp}, fmt='int', explain='Opponent field goal attempts the team blocked.')
    XP = P[P.play_type == 'extra_point']
    add('xp_pct', 'Extra point percentage', 'Special teams', True, by(XP, 'posteam', lambda g: (g.extra_point_result == 'good').mean() * 100), fmt='pct', explain='Extra points made divided by attempts.')
    PU = P[(P.punt_attempt == 1) & (P.punt_blocked.fillna(0) == 0)]
    PU = PU.assign(net=PU.kick_distance - PU.return_yards.fillna(0) - 20 * PU.touchback.fillna(0))
    add('punt_avg', 'Punt average (gross yards)', 'Special teams', True, by(PU, 'posteam', lambda g: g.kick_distance.mean()), explain='Average distance of punts, before returns.')
    add('punt_net', 'Net punt average (yards)', 'Special teams', True, by(PU, 'posteam', lambda g: g.net.mean()), explain='Punt distance minus return yards, with a 20-yard deduction for touchbacks.')
    add('punt_in20', 'Punts inside the 20, share', 'Special teams', True, by(PU, 'posteam', lambda g: g.punt_inside_twenty.fillna(0).mean() * 100), fmt='pct', explain='Share of punts that land inside the opponent 20-yard line.')
    add('punt_tb', 'Punt touchback rate', 'Special teams', False, by(PU, 'posteam', lambda g: g.touchback.fillna(0).mean() * 100), fmt='pct', explain='Share of punts that go into the end zone for a touchback; lower is better.')
    add('punt_blocked_ag', 'Punts blocked against', 'Special teams', False, {t: int(((P.punt_attempt == 1) & (P.posteam == t) & (P.punt_blocked == 1)).sum()) for t in gp}, fmt='int', explain='Own punts that were blocked.')
    PR = P[(P.punt_attempt == 1) & P.return_yards.notna() & (P.touchback.fillna(0) == 0)]
    add('punt_ret_avg', 'Punt return average (yards)', 'Special teams', True, by(PR, 'defteam', lambda g: g.return_yards.mean()), explain='Average yards per punt return by the team\'s returners.')
    add('punt_ret_allowed', 'Punt return average allowed (yards)', 'Special teams', False, by(PR, 'posteam', lambda g: g.return_yards.mean()), explain='Average yards the opponent gains on returns of this team\'s punts; lower is better.')
    KO = P[P.kickoff_attempt == 1]
    add('ko_tb', 'Kickoff touchback rate', 'Special teams', True, by(KO, 'posteam', lambda g: g.touchback.fillna(0).mean() * 100), fmt='pct', explain='Share of the team\'s kickoffs that are touchbacks.')
    KR = KO[KO.return_yards.notna() & (KO.touchback.fillna(0) == 0)]
    add('ko_ret_avg', 'Kickoff return average (yards)', 'Special teams', True, by(KR, 'defteam', lambda g: g.return_yards.mean()), explain='Average yards per kickoff return by the team.')
    add('ko_ret_allowed', 'Kickoff return average allowed (yards)', 'Special teams', False, by(KR, 'posteam', lambda g: g.return_yards.mean()), explain='Average yards opponents gain returning this team\'s kickoffs; lower is better.')
    RT = P[(P.return_touchdown == 1) & P.td_team.notna()]
    add('st_td_for', 'Return touchdowns (kick, punt, turnover returns)', 'Special teams', True, {t: int((RT.td_team == t).sum()) for t in gp}, fmt='int', explain='Touchdowns scored on returns, counting kickoffs and punts.')
    STP = P[P.play_type.isin(['kickoff', 'punt', 'field_goal', 'extra_point']) & P.posteam.notna()]
    add('st_epa', 'Special teams EPA per kicking play', 'Special teams', True, by(STP, 'posteam', lambda g: g.epa.mean()), fmt='epa', explain='Expected points added on the team\'s own kicks (kickoffs, punts, field goals, extra points). Above zero means the unit adds points.')
    # ---- per-game sums for trend and bye-week splits: team -> [[week, <offense sums>, <defense sums>], ...]
    weeks = {}
    try:
        OPW = OP[['week', 'posteam', 'defteam', 'play_type', 'yards_gained', 'epa', 'success', 'sack', 'interception', 'fumble_lost', 'third_down_converted', 'third_down_failed', 'down']].copy()
        OPW['fl'] = OPW.fumble_lost.fillna(0); OPW['ic'] = OPW.interception.fillna(0); OPW['sk'] = OPW.sack.fillna(0)
        OPW['t3a'] = ((OPW.down == 3) & ((OPW.third_down_converted.fillna(0) + OPW.third_down_failed.fillna(0)) > 0)).astype(int)
        OPW['t3c'] = ((OPW.down == 3) & (OPW.third_down_converted.fillna(0) > 0)).astype(int)
        OPW['isp'] = (OPW.play_type == 'pass').astype(int); OPW['isr'] = (OPW.play_type == 'run').astype(int)
        OPW['pe'] = OPW.epa.where(OPW.isp == 1, 0).fillna(0); OPW['re'] = OPW.epa.where(OPW.isr == 1, 0).fillna(0)
        OPW['ep'] = OPW.epa.fillna(0); OPW['sc'] = OPW.success.fillna(0)
        def sums(df, key):
            g = df.groupby([key, 'week']).agg(n=('yards_gained', 'size'), yds=('yards_gained', 'sum'), epa=('ep', 'sum'), np_=('isp', 'sum'), pe=('pe', 'sum'), nr=('isr', 'sum'), re=('re', 'sum'),
                                              sc=('sc', 'sum'), t3a=('t3a', 'sum'), t3c=('t3c', 'sum'), gv=('fl', 'sum'), ic=('ic', 'sum'), sk=('sk', 'sum'))
            return g
        O = sums(OPW, 'posteam'); Dd = sums(OPW, 'defteam')
        for (t, w), r in O.iterrows():
            if t not in gp: continue
            d = Dd.loc[(t, w)] if (t, w) in Dd.index else None
            row = [int(w), int(r.n), int(r.yds), rnd(r.epa, 2), int(r.np_), rnd(r.pe, 2), int(r.nr), rnd(r.re, 2), int(r.sc), int(r.t3a), int(r.t3c), int(r.gv + r.ic), int(r.sk)]
            row += ([int(d.n), int(d.yds), rnd(d.epa, 2), int(d.gv + d.ic), int(d.sk)] if d is not None else [0, 0, 0, 0, 0])
            weeks.setdefault(t, []).append(row)
        for t in weeks: weeks[t].sort()
    except Exception as e:
        print('team weeks skipped:', e)
    return dict(metrics=M, games_played=gp, season=SEASON, weeks=weeks,
                week_cols=['week', 'off_plays', 'off_yards', 'off_epa', 'pass_plays', 'pass_epa', 'rush_plays', 'rush_epa', 'successes', 'third_att', 'third_conv', 'giveaways', 'sacks_taken',
                           'def_plays', 'def_yards', 'def_epa', 'takeaways', 'sacks_made'])


# ------------------------------------------------------------------------------------------------ player tables
STATS = [
    # id, label, kind, column or expr, positions(None=all), aliases
    ('passing_yards', 'Passing yards', 'sum', 'passing_yards', 'QB', 'pass yards passing yardage'),
    ('passing_tds', 'Passing touchdowns', 'sum', 'passing_tds', 'QB', 'pass tds touchdown passes'),
    ('passing_ints', 'Interceptions thrown', 'sum', 'passing_interceptions', 'QB', 'interceptions thrown picks thrown'),
    ('completions', 'Completions', 'sum', 'completions', 'QB', 'completed passes'),
    ('pass_attempts', 'Pass attempts', 'sum', 'attempts', 'QB', 'attempts throws'),
    ('passing_epa', 'Passing EPA (total)', 'sum', 'passing_epa', 'QB', 'epa passing expected points added'),
    ('passing_air_yards', 'Passing air yards', 'sum', 'passing_air_yards', 'QB', 'air yards'),
    ('passing_first_downs', 'Passing first downs', 'sum', 'passing_first_downs', 'QB', 'first downs passing'),
    ('sacks_taken', 'Sacks taken', 'sum', 'sacks_suffered', 'QB', 'sacked times sacked'),
    ('rushing_yards', 'Rushing yards', 'sum', 'rushing_yards', None, 'rush yards rushing yardage ground'),
    ('rushing_tds', 'Rushing touchdowns', 'sum', 'rushing_tds', None, 'rush tds rushing touchdown'),
    ('carries', 'Carries', 'sum', 'carries', None, 'rushing attempts rush attempts'),
    ('rushing_first_downs', 'Rushing first downs', 'sum', 'rushing_first_downs', None, 'first downs rushing'),
    ('rushing_epa', 'Rushing EPA (total)', 'sum', 'rushing_epa', None, 'rush epa'),
    ('receptions', 'Receptions', 'sum', 'receptions', None, 'catches receptions'),
    ('receiving_yards', 'Receiving yards', 'sum', 'receiving_yards', None, 'rec yards receiving yardage'),
    ('receiving_tds', 'Receiving touchdowns', 'sum', 'receiving_tds', None, 'rec tds receiving touchdown'),
    ('targets', 'Targets', 'sum', 'targets', None, 'targeted'),
    ('receiving_air_yards', 'Receiving air yards', 'sum', 'receiving_air_yards', None, 'air yards receiving'),
    ('yards_after_catch', 'Yards after the catch', 'sum', 'receiving_yards_after_catch', None, 'yac'),
    ('receiving_first_downs', 'Receiving first downs', 'sum', 'receiving_first_downs', None, 'first downs receiving'),
    ('receiving_epa', 'Receiving EPA (total)', 'sum', 'receiving_epa', None, 'rec epa'),
    ('total_tds', 'Total touchdowns (pass, rush, receive)', 'sum', 'total_tds', None, 'touchdowns tds scores'),
    ('scrimmage_yards', 'Yards from scrimmage (rush + receive)', 'sum', 'scrimmage_yards', None, 'scrimmage all purpose total yards'),
    ('total_offense', 'Total yards (pass + rush)', 'sum', 'total_offense', 'QB', 'total yards offense'),
    ('fumbles_lost', 'Fumbles lost', 'sum', 'fumbles_lost_total', None, 'fumbles lost lost fumbles'),
    ('def_sacks', 'Sacks', 'sum', 'def_sacks', None, 'sack'),
    ('def_qb_hits', 'QB hits', 'sum', 'def_qb_hits', None, 'quarterback hits hits'),
    ('tackles_for_loss', 'Tackles for loss', 'sum', 'def_tackles_for_loss', None, 'tfl'),
    ('def_ints', 'Interceptions', 'sum', 'def_interceptions', None, 'picks interception defense'),
    ('pass_defended', 'Passes defended', 'sum', 'def_pass_defended', None, 'pass breakups pbu deflections'),
    ('tackles', 'Tackles (solo + assisted)', 'sum', 'tackles', None, 'combined tackles'),
    ('solo_tackles', 'Solo tackles', 'sum', 'def_tackles_solo', None, 'solo'),
    ('forced_fumbles', 'Forced fumbles', 'sum', 'def_fumbles_forced', None, 'ff strip sacks'),
    ('fumble_recoveries', 'Fumble recoveries (opponent)', 'sum', 'fumble_recovery_opp', None, 'recoveries recovered fumbles'),
    ('def_tds', 'Defensive touchdowns', 'sum', 'def_tds', None, 'pick six defensive scores'),
    ('int_return_yards', 'Interception return yards', 'sum', 'def_interception_yards', None, 'pick return yards'),
    ('safeties', 'Safeties', 'sum', 'def_safeties', None, 'safety'),
    ('blocked_kicks', 'Blocked kicks (punt, field goal, extra point)', 'sum', 'blocked_kicks', None, 'blocks blocked punts blocked field goals'),
    ('fg_made', 'Field goals made', 'sum', 'fg_made', 'K', 'field goals fgs kicker'),
    ('fg_att', 'Field goal attempts', 'sum', 'fg_att', 'K', 'field goal attempts'),
    ('fg_50_plus', 'Field goals made from 50+ yards', 'sum', 'fg_50_plus', 'K', 'long field goals 50 yard'),
    ('fg_long', 'Longest field goal (yards)', 'max', 'fg_long', 'K', 'long field goal longest kick'),
    ('pat_made', 'Extra points made', 'sum', 'pat_made', 'K', 'pats extra points xp'),
    ('kicker_points', 'Kicking points', 'sum', 'kicker_points', 'K', 'points scored kicker'),
    ('gwfg_made', 'Game-winning field goals made', 'sum', 'gwfg_made', 'K', 'game winning field goals game-winners'),
    ('punts', 'Punts', 'sum', 'pt_att', 'P', 'punt attempts punter'),
    ('punt_yards', 'Punt yards', 'sum', 'pt_yards', 'P', 'punting yards'),
    ('punts_inside_20', 'Punts inside the 20', 'sum', 'pt_inside_20', 'P', 'inside twenty coffin corner'),
    ('punt_long', 'Longest punt (yards)', 'max', 'pt_long', 'P', 'long punt longest punt'),
    ('punt_returns', 'Punt returns', 'sum', 'punt_returns', None, 'punt returner'),
    ('punt_return_yards', 'Punt return yards', 'sum', 'punt_return_yards', None, 'punt return'),
    ('kick_returns', 'Kickoff returns', 'sum', 'kickoff_returns', None, 'kick returner kickoff returner'),
    ('kick_return_yards', 'Kickoff return yards', 'sum', 'kickoff_return_yards', None, 'kickoff return'),
    ('return_tds', 'Special teams touchdowns', 'sum', 'special_teams_tds', None, 'return touchdowns return tds kick return td punt return td'),
    ('penalties', 'Penalties', 'sum', 'penalties', None, 'flags'),
    ('penalty_yards', 'Penalty yards', 'sum', 'penalty_yards', None, 'flag yards'),
]
# rate stats: id, label, numerator, denominator, scale, min denominator (season, career), positions, aliases
RATES = [
    ('fg_pct', 'Field goal percentage', 'fg_made', 'fg_att', 100, (15, 40), 'K', 'field goal percentage accuracy kicker pct'),
    ('punt_avg', 'Punt average (gross yards)', 'pt_yards', 'pt_att', 1, (30, 80), 'P', 'punting average gross average'),
    ('punt_net_avg', 'Net punting average', 'pt_net_yards', 'pt_att', 1, (30, 80), 'P', 'net punt average net average'),
    ('ypc', 'Yards per carry', 'rushing_yards', 'carries', 1, (100, 300), None, 'yards per rush ypc rushing average'),
    ('yds_per_rec', 'Yards per reception', 'receiving_yards', 'receptions', 1, (30, 100), None, 'yards per catch ypr'),
    ('yds_per_target', 'Yards per target', 'receiving_yards', 'targets', 1, (40, 120), None, 'ypt'),
    ('comp_pct', 'Completion percentage', 'completions', 'attempts', 100, (150, 450), 'QB', 'completion percentage accuracy comp pct'),
    ('pass_ypa', 'Yards per pass attempt', 'passing_yards', 'attempts', 1, (150, 450), 'QB', 'ypa yards per attempt'),
    ('pass_td_pct', 'Touchdown pass rate', 'passing_tds', 'attempts', 100, (150, 450), 'QB', 'td percentage touchdown percentage'),
    ('kr_avg', 'Kickoff return average', 'kickoff_return_yards', 'kickoff_returns', 1, (8, 20), None, 'kick return average kickoff return average'),
    ('pr_avg', 'Punt return average', 'punt_return_yards', 'punt_returns', 1, (8, 20), None, 'punt return average'),
]
POSGRP = {'QB': 'QB', 'RB': 'RB', 'FB': 'RB', 'HB': 'RB', 'WR': 'WR', 'TE': 'TE', 'K': 'K', 'P': 'P', 'LS': 'LS'}
DEFPOS = {'DE', 'DT', 'NT', 'DL', 'LB', 'ILB', 'OLB', 'MLB', 'CB', 'S', 'SS', 'FS', 'DB'}


def load_weekly(D, FIRST, SEASON, tm):
    frames = []
    for y in range(FIRST, SEASON + 1):
        fp = D + 'stats_player_week_%d.csv' % y
        if os.path.exists(fp): frames.append(pd.read_csv(fp, low_memory=False))
    W = pd.concat(frames, ignore_index=True); del frames
    for c in W.columns:  # 28 seasons of weekly stats: small number types keep this under ~1 GB on a laptop
        k = W[c].dtype.kind
        if k == 'f': W[c] = W[c].fillna(0).astype('float32')
        elif k == 'i' and W[c].abs().max() < 2**31: W[c] = W[c].astype('int32')  # int32, never smaller: sums of big careers must not overflow
    W['team'] = W.team.map(tm)
    W['opponent_team'] = W.opponent_team.map(tm)
    W = W[W.player_id.notna() & W.player_display_name.notna() & ~W.player_id.astype(str).isin(['0', '', 'nan'])].copy()
    g = lambda c: W[c] if c in W else 0
    W['tackles'] = g('def_tackles_solo') + g('def_tackle_assists')
    W['total_tds'] = g('passing_tds') + g('rushing_tds') + g('receiving_tds')
    W['scrimmage_yards'] = g('rushing_yards') + g('receiving_yards')
    W['total_offense'] = g('passing_yards') + g('rushing_yards')
    W['blocked_kicks'] = g('def_punt_blocks') + g('def_fg_blocks') + g('def_pat_blocks')
    W['fg_50_plus'] = g('fg_made_50_59') + g('fg_made_60_')
    W['kicker_points'] = g('fg_made') * 3 + g('pat_made')
    W['pos_grp'] = W.position.map(lambda p: POSGRP.get(str(p), 'DEF' if str(p) in DEFPOS else 'OL/OTHER'))
    return W


def build_leaders(W, SEASON, FIRST, result_str):
    out = dict(stats=[], game=[], season=[], career=[])
    cat = []
    name_of = W.sort_values(['season', 'week']).groupby('player_id').agg(name=('player_display_name', 'last'), pos=('position', 'last'), team=('team', 'last'), last=('season', 'last'))
    WR = W[W.season_type == 'REG']  # season and career totals are regular season only; single games keep the playoff flag
    games_of = WR.groupby(['player_id', 'season']).size()
    seas = {}  # pid -> season -> sums
    sums_cols = set()
    for sid, label, kind, col, pos, alias in STATS:
        if col not in W: continue
        sums_cols.add(col)
    keep = sorted(sums_cols | {'attempts', 'completions', 'passing_yards', 'passing_tds', 'rushing_yards', 'carries', 'receiving_yards', 'receptions', 'targets', 'fg_made', 'fg_att', 'pt_yards', 'pt_att', 'pt_net_yards', 'kickoff_return_yards', 'kickoff_returns', 'punt_return_yards', 'punt_returns'} & set(W.columns))
    S = WR.groupby(['player_id', 'season'])[keep].sum()
    Smax = WR.groupby(['player_id', 'season'])[[c for c in ('fg_long', 'pt_long') if c in W]].max()
    C = WR.groupby('player_id')[keep].sum()
    Cmax = WR.groupby('player_id')[[c for c in ('fg_long', 'pt_long') if c in W]].max()
    ncareer_seasons = WR.groupby('player_id').season.nunique()
    seasons_list = list(range(FIRST, SEASON + 1))
    for sid, label, kind, col, pos, alias in STATS:
        if col not in W: continue
        posset = {pos} if pos else None
        cat.append(dict(id=sid, label=label, pos=pos, rate=False, alias=alias))
        # ---- single game
        G = W[W[col] > 0].copy()
        if pos: G = G[G.pos_grp == pos]
        top = G.sort_values(col, ascending=False).head(100)
        for r in top.itertuples():
            out['game'].append([sid, r.player_id, r.player_display_name, str(r.position), r.team, r.opponent_team, int(r.season), int(r.week), nz(float(getattr(r, col))), 1 if str(r.season_type) != 'REG' else 0, result_str(getattr(r, 'game_id', None), r.team)])
        # ---- season
        src = Smax[col] if (kind == 'max') else S[col]
        ser = src[src > 0]
        if pos:
            ser = ser[[name_of.pos.get(p, '') is not None and POSGRP.get(str(name_of.pos.get(p, '')), 'DEF' if str(name_of.pos.get(p, '')) in DEFPOS else '') == pos for p, _ in ser.index]]
        pick = set(ser.sort_values(ascending=False).head(100).index)
        for s_ in seasons_list:
            sub = ser[ser.index.get_level_values(1) == s_]
            pick |= set(sub.sort_values(ascending=False).head(80 if s_ == SEASON else 10).index)
        for (pid, s_) in pick:
            n = name_of.loc[pid]
            tm_ = W[(W.player_id == pid) & (W.season == s_)].sort_values('week').team.iloc[-1] if False else None
            out['season'].append([sid, pid, str(n['name']), str(n['pos']), None, int(s_), nz(float(ser[(pid, s_)])), int(games_of.get((pid, s_), 0))])
        # ---- career
        csrc = Cmax[col] if kind == 'max' else C[col]
        cs = csrc[csrc > 0]
        if pos:
            cs = cs[[POSGRP.get(str(name_of.pos.get(p, '')), 'DEF' if str(name_of.pos.get(p, '')) in DEFPOS else '') == pos for p in cs.index]]
        for pid, v in cs.sort_values(ascending=False).head(100).items():
            n = name_of.loc[pid]
            out['career'].append([sid, pid, str(n['name']), str(n['pos']), str(n['team']), nz(float(v)), int(ncareer_seasons.get(pid, 1)), int(n['last'])])
    # ---- rate stats (season and career only, with minimums)
    for sid, label, num, den, scale, mins, pos, alias in RATES:
        if num not in W or den not in W: continue
        cat.append(dict(id=sid, label=label, pos=pos, rate=True, alias=alias, min_season=mins[0], min_career=mins[1]))
        ss = S[[num, den]].copy(); ss = ss[ss[den] >= mins[0]]
        ss['v'] = ss[num] / ss[den] * scale
        if pos: ss = ss[[POSGRP.get(str(name_of.pos.get(p, '')), 'DEF' if str(name_of.pos.get(p, '')) in DEFPOS else '') == pos for p, _ in ss.index]]
        pick = set(ss.v.sort_values(ascending=False).head(60).index)
        for s_ in seasons_list:
            sub = ss[ss.index.get_level_values(1) == s_]
            pick |= set(sub.v.sort_values(ascending=False).head(40 if s_ == SEASON else 10).index)
        for (pid, s_) in pick:
            n = name_of.loc[pid]
            out['season'].append([sid, pid, str(n['name']), str(n['pos']), None, int(s_), round(float(ss.v[(pid, s_)]), 2), int(ss[den][(pid, s_)])])
        cc = C[[num, den]].copy(); cc = cc[cc[den] >= mins[1]]; cc['v'] = cc[num] / cc[den] * scale
        if pos: cc = cc[[POSGRP.get(str(name_of.pos.get(p, '')), 'DEF' if str(name_of.pos.get(p, '')) in DEFPOS else '') == pos for p in cc.index]]
        for pid, v in cc.v.sort_values(ascending=False).head(60).items():
            n = name_of.loc[pid]
            out['career'].append([sid, pid, str(n['name']), str(n['pos']), str(n['team']), round(float(v), 2), int(ncareer_seasons.get(pid, 1)), int(n['last'])])
    out['stats'] = cat
    # team on each season row: last team that season
    lt = W.sort_values('week').groupby(['player_id', 'season']).team.last()
    for r in out['season']:
        r[4] = str(lt.get((r[1], r[5]), ''))
    return out


def build_specialists(W, SEASON, result_str):
    sp = {}
    W = W[W.season_type == 'REG']  # specialist season lines are regular season
    def line(r):
        return r
    # kickers, punters, returners
    S = W.groupby(['player_id', 'season']).agg(team=('team', 'last'), g=('week', 'count'), pos=('position', 'last'), name=('player_display_name', 'last'))
    cols = [c for c in W.columns if c.startswith(('fg_', 'pat_', 'pt_', 'gwfg_')) and not c.endswith(('_list', '_distance'))] + ['kickoff_returns', 'kickoff_return_yards', 'punt_returns', 'punt_return_yards', 'special_teams_tds']
    cols = [c for c in cols if c in W.columns]
    sums = W.groupby(['player_id', 'season'])[cols].sum()
    mx = W.groupby(['player_id', 'season'])[[c for c in ('fg_long', 'pt_long') if c in W]].max()
    for (pid, s_), r in sums.iterrows():
        info = S.loc[(pid, s_)]
        pos = str(info.pos)
        role = None
        if r.get('fg_att', 0) > 0 or r.get('pat_att', 0) > 0: role = 'K'
        elif r.get('pt_att', 0) > 0: role = 'P'
        elif r.get('kickoff_returns', 0) + r.get('punt_returns', 0) >= 8: role = 'R'
        if not role: continue
        e = sp.setdefault(pid, dict(n=str(info['name']), pos=pos, roles=[], team=str(info.team), seasons=[]))
        if role not in e['roles']: e['roles'].append(role)
        d = dict(season=int(s_), team=str(info.team), games=int(info.g))
        if role == 'K':
            att = int(r.fg_att)
            d.update(fg_made=int(r.fg_made), fg_att=att, fg_pct=rnd(r.fg_made / att * 100) if att else None, fg_long=int(mx.fg_long.get((pid, s_), 0)),
                     xp=str(int(r.pat_made)) + '/' + str(int(r.pat_att)), gwfg_made=int(r.gwfg_made) if 'gwfg_made' in r else 0)
            bk = {}
            for lab, lo in (('0-29', ('fg_made_0_19', 'fg_made_20_29', 'fg_missed_0_19', 'fg_missed_20_29')), ('30-39', ('fg_made_30_39', 'fg_missed_30_39')), ('40-49', ('fg_made_40_49', 'fg_missed_40_49')), ('50+', ('fg_made_50_59', 'fg_made_60_', 'fg_missed_50_59', 'fg_missed_60_'))):
                m = sum(r.get(c, 0) for c in lo if 'made' in c); x = sum(r.get(c, 0) for c in lo if 'missed' in c)
                if m + x: bk[lab] = '%d/%d' % (m, m + x)
            d['by_distance_made_att'] = bk
        elif role == 'P':
            n = int(r.pt_att)
            d.update(punts=n, avg=rnd(r.pt_yards / n) if n else None, net_avg=rnd(r.pt_net_yards / n) if n and 'pt_net_yards' in r else None, inside_20=int(r.pt_inside_20), touchbacks=int(r.pt_touchback), long=int(mx.pt_long.get((pid, s_), 0)), blocked=int(r.pt_blocked))
        else:
            kr, pr = int(r.kickoff_returns), int(r.punt_returns)
            d.update(kick_returns=kr, kick_return_avg=rnd(r.kickoff_return_yards / kr) if kr else None, punt_returns=pr, punt_return_avg=rnd(r.punt_return_yards / pr) if pr else None, special_teams_tds=int(r.special_teams_tds))
        d['role'] = role
        e['seasons'].append(d)
        e['team'] = str(info.team)
    # this year week by week for kickers and punters
    cur = W[(W.season == SEASON) & (W.season_type == 'REG')]
    for pid, e in sp.items():
        rows = cur[cur.player_id == pid].sort_values('week')
        wk = []
        for x in rows.itertuples():
            d = dict(week=int(x.week), opp=x.opponent_team, result=result_str(getattr(x, 'game_id', None), x.team))
            if 'K' in e['roles'] and x.fg_att + x.pat_att > 0:
                d['kicks'] = 'FG %d/%d%s, XP %d/%d' % (x.fg_made, x.fg_att, (' (long %d)' % x.fg_long) if x.fg_made else '', x.pat_made, x.pat_att)
                if isinstance(getattr(x, 'fg_missed_list', None), str) and x.fg_missed_list: d['fg_missed_from'] = x.fg_missed_list
            elif 'P' in e['roles'] and x.pt_att > 0:
                d['punting'] = '%d punts, %.1f avg, %d inside 20' % (x.pt_att, x.pt_yards / x.pt_att, x.pt_inside_20)
            elif 'R' in e['roles'] and x.kickoff_returns + x.punt_returns > 0:
                d['returns'] = '%d kick returns for %d, %d punt returns for %d' % (x.kickoff_returns, x.kickoff_return_yards, x.punt_returns, x.punt_return_yards)
            else: continue
            wk.append(d)
        e['last_games'] = wk[-4:]
    for e in sp.values(): e['seasons'].sort(key=lambda d: d['season'])
    return sp


def build_player_extra(D, SEASON, tm):
    out = {}
    idmap = {}
    pp = D + 'players.csv'
    if os.path.exists(pp):
        pl = pd.read_csv(pp, low_memory=False, usecols=['gsis_id', 'pfr_id'])
        idmap = {r.pfr_id: r.gsis_id for r in pl.dropna().itertuples()}
    sn = D + 'snap_counts_%d.csv' % SEASON
    if os.path.exists(sn):
        S = pd.read_csv(sn); S = S[S.game_type == 'REG']
        S['gsis'] = S.pfr_player_id.map(idmap)
        S = S[S.gsis.notna()]
        for pid, g in S.groupby('gsis'):
            g = g.sort_values('week'); e = out.setdefault(pid, {})
            sn_ = {}
            for k, lab in (('offense', 'offense'), ('defense', 'defense'), ('st', 'special_teams')):
                tot = int(g[k + '_snaps'].sum() if k != 'st' else g['st_snaps'].sum()) if (k + '_snaps') in g else 0
                played = g[g[k + '_pct'] > 0]
                if tot > 0:
                    sn_[lab] = dict(snaps=tot, games=int(len(played)), avg_share_pct=rnd(played[k + '_pct'].mean() * 100), last_3_games_share_pct=[rnd(v * 100, 0) for v in played[k + '_pct'].tail(3)])
            if sn_: e['snaps'] = sn_
    def rd(kind):
        fp = D + 'advstats_week_%s_%d.csv' % (kind, SEASON)
        if not os.path.exists(fp): return None
        d = pd.read_csv(fp); d = d[d.game_type == 'REG']; d['gsis'] = d.pfr_player_id.map(idmap); return d[d.gsis.notna()]
    P_ = rd('pass')
    if P_ is not None:
        for pid, g in P_.groupby('gsis'):
            e = out.setdefault(pid, {})
            e['pfr_qb'] = dict(times_pressured=int(g.times_pressured.sum()), times_blitzed=int(g.times_blitzed.sum()), times_hurried=int(g.times_hurried.sum()), times_hit=int(g.times_hit.sum()),
                               bad_throws=int(g.passing_bad_throws.sum()), drops_by_receivers=int(g.passing_drops.sum()), games=int(len(g)))
    R_ = rd('rush')
    if R_ is not None:
        for pid, g in R_.groupby('gsis'):
            c = g.carries.sum()
            if c < 1: continue
            e = out.setdefault(pid, {})
            e['pfr_rush'] = dict(carries=int(c), yards_before_contact=int(g.rushing_yards_before_contact.sum()), before_contact_per_carry=rnd(g.rushing_yards_before_contact.sum() / c, 2),
                                 after_contact_per_carry=rnd(g.rushing_yards_after_contact.sum() / c, 2), broken_tackles=int(g.rushing_broken_tackles.sum()))
    C_ = rd('rec')
    if C_ is not None:
        for pid, g in C_.groupby('gsis'):
            e = out.setdefault(pid, {})
            e['pfr_rec'] = dict(drops=int(g.receiving_drop.sum()), broken_tackles=int(g.receiving_broken_tackles.sum()), games=int(len(g)))
    F_ = rd('def')
    if F_ is not None:
        for pid, g in F_.groupby('gsis'):
            t = g.def_targets.sum(); mt = g.def_missed_tackles.sum(); tk = g.def_tackles_combined.sum()
            e = out.setdefault(pid, {})
            d = dict(pressures=int(g.def_pressures.sum()), sacks=rnd(g.def_sacks.sum()), hurries=int(g.def_times_hurried.sum()), qb_hits=int(g.def_times_hitqb.sum()), blitzes=int(g.def_times_blitzed.sum()),
                     tackles=int(tk), missed_tackles=int(mt), missed_tackle_pct=rnd(mt / (tk + mt) * 100) if tk + mt else None)
            if t >= 5:
                d.update(targets_in_coverage=int(t), completions_allowed=int(g.def_completions_allowed.sum()), completion_pct_allowed=rnd(g.def_completions_allowed.sum() / t * 100),
                         yards_allowed=int(g.def_yards_allowed.sum()), yards_per_target_allowed=rnd(g.def_yards_allowed.sum() / t, 2), tds_allowed=int(g.def_receiving_td_allowed.sum()),
                         passer_rating_allowed=rnd((g.def_passer_rating_allowed * g.def_targets).sum() / t), interceptions=int(g.def_ints.sum()))
            e['pfr_def'] = d
    return out


PS_COLS = {
    'QB': [('completions', 'completions'), ('attempts', 'attempts'), ('passing_yards', 'passing_yards'), ('passing_tds', 'passing_tds'), ('interceptions', 'passing_interceptions'), ('sacked', 'sacks_suffered'), ('rushing_yards', 'rushing_yards'), ('rushing_tds', 'rushing_tds')],
    'RB': [('carries', 'carries'), ('rushing_yards', 'rushing_yards'), ('rushing_tds', 'rushing_tds'), ('receptions', 'receptions'), ('receiving_yards', 'receiving_yards'), ('receiving_tds', 'receiving_tds'), ('targets', 'targets')],
    'REC': [('targets', 'targets'), ('receptions', 'receptions'), ('receiving_yards', 'receiving_yards'), ('receiving_tds', 'receiving_tds'), ('carries', 'carries'), ('rushing_yards', 'rushing_yards'), ('rushing_tds', 'rushing_tds')],
    'DEF': [('tackles', 'tackles'), ('solo_tackles', 'def_tackles_solo'), ('tackles_for_loss', 'def_tackles_for_loss'), ('sacks', 'def_sacks'), ('qb_hits', 'def_qb_hits'), ('interceptions', 'def_interceptions'), ('passes_defended', 'def_pass_defended'), ('forced_fumbles', 'def_fumbles_forced'), ('defensive_tds', 'def_tds')],
    'K': [('fg_made', 'fg_made'), ('fg_attempted', 'fg_att'), ('xp_made', 'pat_made'), ('xp_attempted', 'pat_att'), ('fg_made_50_plus', 'fg_50_plus')],
    'P': [('punts', 'pt_att'), ('punt_yards', 'pt_yards')],
}
PS_GRP = {'QB': 'QB', 'RB': 'RB', 'WR': 'REC', 'TE': 'REC', 'DEF': 'DEF', 'K': 'K', 'P': 'P'}


def build_player_seasons(W):
    """One compact row per player-season (regular season) for comparisons: [player index, season, group, team, games, stats...]."""
    WR = W[(W.season_type == 'REG') & W.pos_grp.isin(list(PS_GRP))]
    names, idx, rows = [], {}, []
    for (pid, season), d in WR.sort_values('week').groupby(['player_id', 'season']):
        grp = PS_GRP[d.pos_grp.iloc[-1]]
        cols = PS_COLS[grp]
        vals = []
        for _, c in cols:
            v = float(d[c].sum()) if c in d else 0.0
            vals.append(int(v) if v == int(v) else round(v, 1))
        if not any(vals): continue
        # keep rows that carry a real stat line (drops special-teams-only and garbage-time cameos to keep the file small)
        named = dict(zip([a for a, _ in cols], vals))
        if grp == 'DEF' and not (named['tackles'] >= 5 or named['sacks'] or named['interceptions'] or named['forced_fumbles'] or named['passes_defended'] or named['defensive_tds']): continue
        if grp == 'QB' and named['attempts'] < 3 and named['rushing_yards'] < 20: continue
        if grp in ('RB', 'REC') and (named.get('receiving_yards', 0) + named.get('rushing_yards', 0)) < 10 and not (named.get('receiving_tds', 0) or named.get('rushing_tds', 0)): continue
        if pid not in idx:
            idx[pid] = len(names)
            names.append([d.player_display_name.iloc[-1], d.position.iloc[-1]])
        names[idx[pid]][1] = d.position.iloc[-1]
        rows.append([idx[pid], int(season), grp, d.team.iloc[-1], int(len(d))] + vals)
    return dict(cols={g: [a for a, _ in c] for g, c in PS_COLS.items()}, players=names, rows=rows)


def build(D, SEASON, tm, TEAMS, games, result_str, FIRST=2010):
    print('extra: team stats ...', flush=True)
    ts = team_stats(D, SEASON, tm, TEAMS, games)
    print('extra: player tables ...', flush=True)
    W = load_weekly(D, FIRST, SEASON, tm)
    ld = build_leaders(W, SEASON, FIRST, result_str)
    sp = build_specialists(W, SEASON, result_str)
    px = build_player_extra(D, SEASON, tm)
    ps = build_player_seasons(W)
    print('extra: %d player-season rows for %d players' % (len(ps['rows']), len(ps['players'])))
    print('extra: %d team metrics, %d leader stats, %d game rows, %d season rows, %d career rows, %d specialists, %d players with snaps/PFR' % (
        len(ts.get('metrics', {})), len(ld['stats']), len(ld['game']), len(ld['season']), len(ld['career']), len(sp), len(px)))
    return dict(team_stats=ts, leaders=ld, specialists=sp, player_extra=px, player_seasons=ps,
                sources='nflverse play-by-play, weekly player stats, snap counts and PFR advanced stats (CC BY 4.0 / Pro Football Reference data via nflverse)')

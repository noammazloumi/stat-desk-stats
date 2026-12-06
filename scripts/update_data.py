#!/usr/bin/env python3
"""Refresh data/snapshot.json from nflverse (CC BY 4.0).
Needs: python3 and pandas (pip install pandas). Run weekly, then restart the server.
  python3 scripts/update_data.py            # current season
  NFL_SEASON=2026 python3 scripts/update_data.py
"""
import time, socket
socket.setdefaulttimeout(90)  # a stalled download fails and gets retried instead of hanging
import os, subprocess, sys, urllib.request, urllib.error, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, 'raw')
FIRST = int(os.environ.get('NFL_FIRST', '1999'))
SEASON = int(os.environ.get('NFL_SEASON', datetime.date.today().year if datetime.date.today().month > 7 else datetime.date.today().year - 1))
B = 'https://github.com/nflverse/nflverse-data/releases/download/'
files = {
    'games.csv': B + 'schedules/games.csv',
    'nfl_games_hist.csv': 'https://raw.githubusercontent.com/fivethirtyeight/nfl-elo-game/master/data/nfl_games.csv',
    'players.csv': B + 'players/players.csv',
    'draft_picks.csv': B + 'draft_picks/draft_picks.csv',
    'play_by_play_%d.csv' % SEASON: B + 'pbp/play_by_play_%d.csv' % SEASON,
    'stats_team_week_%d.csv' % SEASON: B + 'stats_team/stats_team_week_%d.csv' % SEASON,
}
for y in range(FIRST, SEASON + 1):
    files['stats_player_week_%d.csv' % y] = B + 'stats_player/stats_player_week_%d.csv' % y
files['snap_counts_%d.csv' % SEASON] = B + 'snap_counts/snap_counts_%d.csv' % SEASON
for k in ('pass', 'rush', 'rec', 'def'):
    files['advstats_week_%s_%d.csv' % (k, SEASON)] = B + 'pfr_advstats/advstats_week_%s_%d.csv' % (k, SEASON)
for y in range(max(FIRST, 2009), SEASON + 1):
    files['injuries_%d.csv' % y] = B + 'injuries/injuries_%d.csv' % y
os.makedirs(RAW, exist_ok=True)
REQUIRED = {'games.csv', 'players.csv', 'play_by_play_%d.csv' % SEASON, 'stats_team_week_%d.csv' % SEASON, 'stats_player_week_%d.csv' % SEASON}
for name, url in files.items():
    dest = os.path.join(RAW, name)
    # past seasons never change; skip them once downloaded
    if os.path.exists(dest) and name.startswith(('stats_player_week_', 'injuries_', 'nfl_games_hist')) and not name.endswith('_%d.csv' % SEASON):
        continue
    print('downloading', name, flush=True)
    try:
        # a shaky connection drops downloads partway or can't look the site up for a moment: try again a few times before giving up
        for attempt in range(6):
            try:
                urllib.request.urlretrieve(url, dest + '.part')
                os.replace(dest + '.part', dest)
                break
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, urllib.error.ContentTooShortError, ConnectionError, TimeoutError, OSError) as e:
                try: os.remove(dest + '.part')
                except OSError: pass
                if attempt == 5:
                    if os.path.exists(dest) and name not in ('games.csv', 'play_by_play_%d.csv' % SEASON, 'stats_player_week_%d.csv' % SEASON, 'stats_team_week_%d.csv' % SEASON):
                        print('  kept the copy from last time (%s): %s' % (e, name), flush=True); break
                    raise
                wait = 5 * (attempt + 1) ** 2
                print('  connection problem (%s), trying again in %d s' % (str(e)[:80], wait), flush=True)
                time.sleep(wait)
    except urllib.error.HTTPError as e:
        try: os.remove(dest + '.part')
        except OSError: pass
        # nflverse doesn't have every file for every year (injury reports start in 2009, for example).
        # Only the core files are required; anything else is skipped so the update still finishes.
        if name in REQUIRED and not os.path.exists(dest):
            raise
        print('  skipped (%s): %s' % (e.code, name), flush=True)
env = dict(os.environ, NFL_RAW=RAW, NFL_OUT=os.path.join(ROOT, 'data', 'snapshot.json'), NFL_SEASON=str(SEASON))
subprocess.check_call([sys.executable, os.path.join(HERE, 'build_snapshot.py')], env=env)
try: subprocess.check_call([sys.executable, os.path.join(HERE, 'add_team_moves.py'), RAW, os.path.join(ROOT, 'data', 'snapshot.json'), str(SEASON)])
except Exception as e: print('team moves step skipped:', e)
try: subprocess.check_call([sys.executable, os.path.join(HERE, 'build_prior.py'), RAW, os.path.join(ROOT, 'data', 'snapshot.json'), str(SEASON)])
except Exception as e: print('prior-season step skipped:', e)
try: subprocess.check_call([sys.executable, os.path.join(HERE, 'build_fantasy.py'), RAW, os.path.join(ROOT, 'data', 'fantasy.json'), str(SEASON)])
except Exception as e: print('fantasy data step skipped:', e)
print('Done. Restart the server to load the new data.')

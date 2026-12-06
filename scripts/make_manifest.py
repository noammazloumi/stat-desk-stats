# Lists the built stats files with their checksums, so Stat Desk can tell a complete download from a half-posted one.
import json, hashlib, os, datetime
files = []
for name in ('snapshot.json', 'fantasy.json', 'plays.json'):
    f = os.path.join('data', name)
    if not os.path.exists(f): continue
    h = hashlib.sha256(open(f, 'rb').read()).hexdigest()
    files.append(dict(p='data/' + name, name=name, h=h, s=os.path.getsize(f)))
meta = json.load(open('data/snapshot.json'))['meta']
json.dump(dict(built=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'), season=meta['season'], through_week=meta['through_week'], files=files), open('manifest.json', 'w'), indent=1)
print('manifest:', meta['season'], 'week', meta['through_week'], [f['name'] for f in files])

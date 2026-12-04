"""Write v/visitors.json: page views per country from GoatCounter (read-only API token in env GC_TOKEN).
Only country code, name and count are kept. Run by hand from the repo root (no CI job):
  GC_TOKEN=... python3 -I .github/scripts/visitors.py muxidixi [fixture.json]

GoatCounter's API sometimes answers 404/5xx for a while. The script retries, and if it still
cannot read the totals it keeps the current v/visitors.json and exits 0."""
import datetime, json, os, re, sys, time, urllib.error, urllib.request

code_site = sys.argv[1]
fixture = sys.argv[2] if len(sys.argv) > 2 else None
OUT = 'v/visitors.json'
world = json.load(open('v/world.json'))['c']
by_name = {v['n'].lower(): k for k, v in world.items()}
by_name.update({'united states': 'US', 'united kingdom': 'GB', 'russia': 'RU', 'south korea': 'KR', 'czechia': 'CZ', 'czech republic': 'CZ', 'hong kong': 'HK', 'taiwan': 'TW', 'vietnam': 'VN', 'turkey': 'TR', 'türkiye': 'TR'})
WAITS = [int(w) for w in os.environ.get('GC_RETRY_WAITS', '10,30,90').split(',') if w]


def fetch(offset):
    if fixture:
        return json.load(open(fixture))
    url = 'https://%s.goatcounter.com/api/v0/stats/locations?limit=100&offset=%d&start=2020-01-01T00:00:00Z' % (code_site, offset)
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + os.environ['GC_TOKEN'], 'Accept': 'application/json'})
    for attempt in range(len(WAITS) + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):  # bad or revoked token: retrying will not help
                raise
            err = 'HTTP %d' % e.code
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            err = str(e)
        if attempt < len(WAITS):
            print('GoatCounter %s, retrying in %ds' % (err, WAITS[attempt]), flush=True)
            time.sleep(WAITS[attempt])
    raise RuntimeError('GoatCounter still failing after %d tries (%s)' % (len(WAITS) + 1, err))


try:
    rows, offset = {}, 0
    while True:
        j = fetch(offset)
        for s in j.get('stats', []):
            i, n = str(s.get('id', '')), str(s.get('name', ''))
            c = i if re.fullmatch(r'[A-Z]{2}', i) else by_name.get(n.lower())
            if c in world:
                rows[c] = rows.get(c, 0) + int(s.get('count', 0))
        if not j.get('more') or fixture:
            break
        offset += 100
except urllib.error.HTTPError as e:
    print('::error::GoatCounter refused the token (HTTP %d): renew the GOATCOUNTER_TOKEN secret' % e.code)
    sys.exit(1)
except RuntimeError as e:
    print('::warning::%s; keeping the current %s' % (e, OUT))
    sys.exit(0)

countries = [{'c': c, 'n': world[c]['n'], 'v': v} for c, v in sorted(rows.items(), key=lambda kv: -kv[1]) if v > 0]
try:
    old = json.load(open(OUT))
except (OSError, ValueError):
    old = {}
if not countries and old.get('countries'):
    print('::warning::GoatCounter returned no countries; keeping the current %s' % OUT)
elif countries == old.get('countries'):
    print(len(countries), 'countries, unchanged')  # no rewrite: no daily date-only commit
else:
    out = {'updated': datetime.date.today().isoformat(), 'countries': countries}
    json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(len(countries), 'countries')

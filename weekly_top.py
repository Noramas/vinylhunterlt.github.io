import json
import os
import urllib.request
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

def key(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value) if not unicodedata.combining(c)).lower().strip()

def main():
    counts = Counter()
    names = {}
    offset = 0
    while True:
        body = {
            'dateRanges': [{'startDate': '6daysAgo', 'endDate': 'today'}],
            'dimensions': [{'name': 'customEvent:artist_name'}, {'name': 'customEvent:album_name'}],
            'metrics': [{'name': 'eventCount'}],
            'dimensionFilter': {'filter': {'fieldName': 'eventName', 'stringFilter': {'matchType': 'EXACT', 'value': 'view_item'}}},
            'limit': 10000, 'offset': offset,
        }
        req = urllib.request.Request(
            'https://analyticsdata.googleapis.com/v1beta/properties/570365311:runReport',
            data=json.dumps(body).encode(),
            headers={'Authorization': 'Bearer ' + os.environ['TOKEN'], 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=60) as response:
            data = json.load(response)
        rows = data.get('rows', [])
        for row in rows:
            artist, album = [v['value'] for v in row['dimensionValues']]
            if any(not v.strip() or v in ('(not set)', '(other)') for v in (artist, album)):
                continue
            k = (key(artist), key(album))
            counts[k] += int(row['metricValues'][0]['value'])
            names[k] = (artist, album)
        offset += len(rows)
        if offset >= data.get('rowCount', 0):
            break
        if not rows:
            raise RuntimeError('Incomplete Analytics pagination')
    # Publish only catalog-matched album names, not arbitrary event parameters.
    catalog = json.loads(Path('records.json').read_text())
    catalog += json.loads(Path('foreign_records.json').read_text())['records']
    available = {}
    for r in catalog:
        if r.get('artist') and r.get('album') and r.get('url'):
            k = (key(r['artist'][:100]), key(r['album'][:100]))
            available[k] = (r['artist'], r['album'])
    ranked = [available[k] for k, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])) if k in available and n > 0][:30]
    result = {'updated_at': datetime.now(timezone.utc).isoformat(), 'albums': ranked}
    Path('weekly_top.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print('Ranked catalog albums:', len(ranked))

if __name__ == '__main__':
    main()

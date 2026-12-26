"""Technology Scouting Radar V5.0: OpenAlex + Crossref academic research.

Requires fetch_articles_v4_1.py in the same folder (keeps V4.1 news).
Modes:
  python fetch_articles_v5.py --backfill  # one-time three-year academic history
  python fetch_articles_v5.py             # weekly news + last 21 days papers
No third-party Python packages. Discovered items remain pending review.
"""
import argparse
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import fetch_articles_v4_1 as previous

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
TODAY = datetime.now(timezone.utc).date()
QUERIES = [
    ('448G Interconnect', '224G PAM4 electrical connector signal integrity'),
    ('448G Interconnect', 'twinax cable insertion loss'),
    ('Low Dk/Df Materials', 'low loss dielectric polymer microwave'),
    ('Low Dk/Df Materials', 'fluoropolymer dielectric loss high frequency'),
    ('Low Dk/Df Materials', 'PMP COC polymer dielectric permittivity'),
    ('Dk/Df Testing', 'microwave dielectric resonator measurement polymer'),
    ('Dk/Df Testing', 'millimeter wave loss tangent permittivity measurement'),
    ('Foaming Technology', 'FEP PFA physical foaming extrusion'),
    ('Foaming Technology', 'fluoropolymer microcellular foaming'),
    ('Foaming Technology', 'nitrogen foamed cable dielectric'),
]

def identity(record):
    doi = str(record.get('doi') or '').lower().strip()
    if doi:
        doi = re.sub(r'^https?://(?:dx\.)?doi\.org/', '', doi)
        doi = re.sub(r'\.v\d+$', '', doi)
        return 'doi:' + doi
    return (record.get('url') or record.get('title_original') or '').strip().casefold()

def abstract_from_index(index):
    if not isinstance(index, dict):
        return ''
    tokens = []
    for word, locations in index.items():
        if isinstance(locations, list):
            tokens.extend((n, word) for n in locations if isinstance(n, int) and 0 <= n < 10000)
    return ' '.join(word for _, word in sorted(tokens))[:5000]

def clean_abstract(text):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', str(text or '')))).strip()[:5000]

def relevant(title, abstract, category):
    # Title anchor is mandatory; abstract adds context, never automatically approves.
    rules = {
        '448G Interconnect': (r'224g|448g|pam4|twinax|serdes|high.speed connector|electrical interconnect|signal integrity',
                              r'connector|cable|socket|interconnect|signal integrity|insertion loss|crosstalk|serdes'),
        'Low Dk/Df Materials': (r'dielectric|permittivity|loss tangent|low.loss|low.dk|low.df|fluoropolymer|pmp|cyclic olefin',
                                r'polymer|fluoropolymer|fep|pfa|ptfe|lcp|pmp|coc|cyclic olefin|resin'),
        'Dk/Df Testing': (r'dielectric|permittivity|loss tangent',
                          r'measurement|characterization|resonator|vna|microwave|millimeter.wave|transmission line'),
        'Foaming Technology': (r'foam|foamed|foaming|microcellular',
                               r'fluoropolymer|fep|pfa|cable|extrusion|dielectric|nitrogen|polymer'),
    }
    first, second = rules[category]
    return bool(re.search(first, title, re.I) and re.search(second, title + ' ' + abstract, re.I))

def published_crossref(item, earliest):
    for field in ('published', 'published-online', 'published-print'):
        parts = (item.get(field) or {}).get('date-parts') or []
        if not parts or not parts[0]:
            continue
        a = parts[0]
        try:
            d = date(int(a[0]), int(a[1]) if len(a) > 1 else 1, int(a[2]) if len(a) > 2 else 1)
            if earliest <= d <= TODAY:
                return d.isoformat()
        except (ValueError, TypeError, OverflowError):
            pass
    return None

def request_json(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'TechnologyScoutingRadar/5.0 (research metadata)'})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def record(title, doi, day, category, publisher, journal, abstract, origin, url):
    item = previous.base_record(title, url, day, publisher, category, 'Research Paper')
    item.update({'doi': doi, 'journal': journal, 'abstract_original': abstract,
                 'summary_en': abstract if len(abstract) >= 40 else '',
                 'discovery_source': origin, 'screening_note': 'Title/abstract heuristic, not full-text verification'})
    return item

def openalex(category, query, earliest):
    params = {'search': query, 'filter': f'from_publication_date:{earliest},to_publication_date:{TODAY}',
              'per_page': 50, 'page': 1, 'sort': 'publication_date:desc'}
    api_key = os.getenv('OPENALEX_API_KEY', '').strip()
    if api_key:
        params['api_key'] = api_key
    payload = request_json('https://api.openalex.org/works?' + urllib.parse.urlencode(params))
    results = []
    for item in payload.get('results', []):
        title = str(item.get('display_name') or item.get('title') or '').strip()
        day = str(item.get('publication_date') or '')
        if not title or not earliest.isoformat() <= day <= TODAY.isoformat():
            continue
        abstract = abstract_from_index(item.get('abstract_inverted_index'))
        if not relevant(title, abstract, category):
            continue
        doi = str(item.get('doi') or '').removeprefix('https://doi.org/')
        source = (item.get('primary_location') or {}).get('source') or {}
        journal = source.get('display_name') or ''
        url = 'https://doi.org/' + urllib.parse.quote(doi, safe='/') if doi else item.get('id', '')
        results.append(record(title, doi, day, category, journal or 'OpenAlex', journal, abstract, 'OpenAlex', url))
    return results

def crossref(category, query, earliest):
    params = urllib.parse.urlencode({'query.bibliographic': query, 'rows': 50, 'sort': 'published', 'order': 'desc',
             'filter': f'from-pub-date:{earliest},until-pub-date:{TODAY}'})
    payload = request_json('https://api.crossref.org/works?' + params)
    results = []
    for item in payload.get('message', {}).get('items', []):
        title = str((item.get('title') or [''])[0]).strip()
        day = published_crossref(item, earliest)
        if not title or not day:
            continue
        abstract = clean_abstract(item.get('abstract'))
        if not relevant(title, abstract, category):
            continue
        doi = str(item.get('DOI') or '')
        journal = str((item.get('container-title') or [''])[0])
        url = 'https://doi.org/' + urllib.parse.quote(doi, safe='/') if doi else item.get('URL', '')
        results.append(record(title, doi, day, category, item.get('publisher') or 'Crossref', journal, abstract, 'Crossref', url))
    return results

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backfill', action='store_true', help='Search three years of research, skipping news')
    args = parser.parse_args()
    earliest = TODAY - timedelta(days=1095 if args.backfill else 21)
    if not args.backfill:
        print('Running existing V4.1 news collector...', flush=True)
        previous.main()
    DATA.mkdir(exist_ok=True)
    db = DATA / 'records.json'
    queue = DATA / 'review_queue.json'
    try:
        approved_data = json.loads(db.read_text(encoding='utf-8')) if db.exists() else {'records': []}
        queue_data = json.loads(queue.read_text(encoding='utf-8')) if queue.exists() else {'records': []}
    except (OSError, ValueError) as exc:
        print('Invalid existing data; not overwriting:', exc)
        return
    approved = {identity(r) for r in approved_data.get('records', []) if isinstance(r, dict)}
    pending = {identity(r): r for r in queue_data.get('records', []) if isinstance(r, dict) and identity(r)}
    successful = 0
    for category, query in QUERIES:
        for source, fn in (('OpenAlex', openalex), ('Crossref', crossref)):
            print(f'Academic {source}: {category} | {query}', flush=True)
            try:
                for r in fn(category, query, earliest):
                    k = identity(r)
                    if not k or k in approved:
                        continue
                    old = pending.get(k)
                    # Prefer the metadata record with the fuller abstract.
                    if not old or len(r.get('summary_en', '')) > len(old.get('summary_en', '')):
                        previous.screened(r)
                        if r['relevance'] != 'Excluded':
                            pending[k] = r
                successful += 1
            except Exception as exc:
                print(f'  {source} request failed: {exc}')
            time.sleep(.3)
    if successful == 0:
        print('All academic requests failed; academic queue not overwritten.')
        return
    pending_list = sorted(pending.values(), key=lambda r: r.get('date', ''), reverse=True)
    previous.write(queue, {'updated_at': datetime.now(timezone.utc).isoformat(),
                           'total': len(pending_list), 'records': pending_list})
    print(f'Mode: {"3-year backfill" if args.backfill else "weekly (21 days)"}; successful academic requests: {successful}')
    print(f'Pending review: {len(pending_list)}; approved records preserved: {len(approved)}')
    print('No pending records were published. Weekly archive still stores approved records only.')

if __name__ == '__main__':
    main()

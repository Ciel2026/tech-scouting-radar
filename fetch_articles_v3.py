"""Technology Scouting Radar V3: bilingual, multi-source records.

Standard library only. Run: python fetch_articles_v3.py
Input: optional manual_sources.json (list of manually reviewed public news/patents/WeChat items).
Output: data/records.json, data/review_queue.json, archive/YYYY-Www.json.
This version automatically searches Crossref research metadata; company news and
patents are imported manually until compliant feeds/APIs are configured.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
ARCHIVE = ROOT / 'archive'
TODAY = datetime.now(timezone.utc).date()
START = TODAY - timedelta(days=730)
TOPICS = {
    '448G Interconnect': {
        'queries': ['224G PAM4 connector signal integrity', 'twinax cable high speed interconnect'],
        'patterns': [r'connector|interconnect|twinax|cable|socket', r'224\s*g|448\s*g|pam4|signal integrity|crosstalk|insertion loss'],
    },
    'Low Dk/Df Materials': {
        'queries': ['low loss dielectric polymer high frequency', 'fluoropolymer dielectric properties'],
        'patterns': [r'polymer|fluoropolymer|fep|pfa|ptfe|pmp|lcp|cyclic olefin', r'dielectric|permittivity|loss tangent|microwave'],
    },
    'Dk/Df Testing': {
        'queries': ['dielectric characterization millimeter wave', 'split post dielectric resonator'],
        'patterns': [r'dielectric|permittivity|loss tangent', r'measur|characteriz|resonator|vna|metrology'],
    },
    'Foaming Technology': {
        'queries': ['FEP physical foaming extrusion', 'PFA nitrogen foam extrusion'],
        'patterns': [r'fep|pfa|fluoropolymer|tetrafluoroethylene', r'foam|microcellular|nucleat'],
    },
}
SOURCES_TO_MONITOR = {
    'Customers': ['NVIDIA', 'Meta', 'Microsoft', 'Google', 'Broadcom'],
    'Interconnect Suppliers': ['TE Connectivity', 'Amphenol', 'Molex', 'Samtec', 'Luxshare'],
    'Materials Suppliers': ['Daikin', 'Chemours', 'Zhejiang Yonghe', 'AGC'],
    'Patent Portals': ['Google Patents', 'Espacenet', 'WIPO PATENTSCOPE', 'CNIPA'],
}

def read_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

def key_for(record):
    return (record.get('doi') or record.get('patent_number') or record.get('url') or record.get('title_original') or '').strip().casefold()

def date_from_crossref(item):
    for field in ('published', 'published-online', 'published-print'):
        parts = (item.get(field) or {}).get('date-parts') or []
        if not parts or not parts[0]:
            continue
        p = parts[0]
        try:
            d = date(int(p[0]), int(p[1]) if len(p)>1 else 1, int(p[2]) if len(p)>2 else 1)
            if START <= d <= TODAY:
                return d.isoformat()
        except (ValueError, TypeError, OverflowError):
            continue
    return None

def relevant(text, patterns):
    return all(re.search(p, text, re.I) for p in patterns)

def fetch_crossref(query, category, patterns):
    params = urllib.parse.urlencode({
        'query.bibliographic': query, 'rows': 30, 'sort': 'published', 'order': 'desc',
        'filter': f'from-pub-date:{START},until-pub-date:{TODAY}',
    })
    req = urllib.request.Request('https://api.crossref.org/works?' + params,
        headers={'User-Agent': 'TechnologyScoutingRadar/3.0 (public metadata research)'})
    with urllib.request.urlopen(req, timeout=30) as response:
        items = json.load(response).get('message', {}).get('items', [])
    out = []
    for item in items:
        titles = item.get('title') or []
        title = re.sub(r'\s+', ' ', str(titles[0])).strip() if titles else ''
        published = date_from_crossref(item)
        if not title or not published or not relevant(title, patterns):
            continue
        doi = str(item.get('DOI') or '').strip()
        out.append({
            'type': 'Research Paper', 'category': category, 'title_original': title,
            'title_en': title, 'language': 'en', 'date': published,
            'source': item.get('publisher') or 'Crossref',
            'publisher': item.get('publisher') or '', 'doi': doi,
            'url': 'https://doi.org/' + urllib.parse.quote(doi, safe='/') if doi else item.get('URL', ''),
            'summary_en': '', 'key_takeaway_en': '', 'search_keyword': query,
            'review_status': 'pending', 'relevance': 'Needs Review',
        })
    return out

def valid_manual(record):
    required = ('title_original', 'url', 'date', 'source', 'type', 'category')
    if not isinstance(record, dict) or any(not record.get(k) for k in required):
        return False
    if record['type'] not in ('Industry News', 'Supplier Update', 'Patent', 'WeChat Article', 'Research Paper'):
        return False
    try:
        date.fromisoformat(record['date'])
    except (ValueError, TypeError):
        return False
    return str(record['url']).startswith(('https://', 'http://'))

def main():
    DATA.mkdir(exist_ok=True)
    ARCHIVE.mkdir(exist_ok=True)
    db_file = DATA / 'records.json'
    queue_file = DATA / 'review_queue.json'
    try:
        previous = read_json(db_file, {'records': []}).get('records', [])
        manual = read_json(ROOT / 'manual_sources.json', [])
    except (OSError, ValueError) as exc:
        print(f'Input JSON error; no files updated: {exc}')
        return
    if not isinstance(manual, list):
        print('manual_sources.json must contain a JSON list; no files updated.')
        return
    approved = {key_for(r): r for r in previous if isinstance(r, dict) and key_for(r)}
    pending = {}
    for item in manual:
        if not valid_manual(item):
            print('Skipped incomplete manual item (requires title_original, url, date, source, type, category).')
            continue
        r = dict(item)
        r.setdefault('language', 'zh' if re.search(r'[\u4e00-\u9fff]', r['title_original']) else 'en')
        r.setdefault('title_en', r['title_original'] if r['language'] == 'en' else '')
        r.setdefault('summary_en', '')
        r.setdefault('key_takeaway_en', '')
        r.setdefault('review_status', 'pending')
        r.setdefault('relevance', 'Needs Review')
        k = key_for(r)
        if r['review_status'] == 'approved':
            approved[k] = r
        elif k not in approved:
            pending[k] = r
    successes = 0
    for category, cfg in TOPICS.items():
        for query in cfg['queries']:
            print('Searching:', query, flush=True)
            try:
                for r in fetch_crossref(query, category, cfg['patterns']):
                    k = key_for(r)
                    if k and k not in approved:
                        pending[k] = r
                successes += 1
            except Exception as exc:
                print('  Search failed:', exc)
            time.sleep(1)
    if not successes and not manual:
        print('No successful retrieval; existing records preserved.')
        return
    # Repeated runs preserve prior approved records. Unreviewed research stays off the public list.
    approved_list = sorted(approved.values(), key=lambda r: r.get('date', ''), reverse=True)
    write_json(db_file, {'updated_at': datetime.now(timezone.utc).isoformat(), 'total': len(approved_list), 'records': approved_list})
    write_json(queue_file, {'updated_at': datetime.now(timezone.utc).isoformat(), 'total': len(pending), 'records': list(pending.values())})
    iso_year, iso_week, _ = TODAY.isocalendar()
    week = f'{iso_year}-W{iso_week:02d}'
    path = ARCHIVE / f'{week}.json'
    old = read_json(path, {'records': []})
    weekly = {key_for(r): r for r in old.get('records', []) if key_for(r)}
    weekly.update({key_for(r): r for r in approved_list if key_for(r) and r.get('date', '') >= (TODAY - timedelta(days=7)).isoformat()})
    write_json(path, {'week': week, 'updated_at': datetime.now(timezone.utc).isoformat(), 'records': list(weekly.values())})
    print(f'Approved records: {len(approved_list)}; review queue: {len(pending)}')
    print(f'Files: {db_file}, {queue_file}, {path}')
    print('Industry/WeChat/patent feeds are NOT yet automated; import reviewed links via manual_sources.json.')

if __name__ == '__main__':
    main()

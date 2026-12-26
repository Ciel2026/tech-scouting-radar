"""V5.2 + EPO OPS worldwide and China patent discovery (requires EPO_OPS_KEY/EPO_OPS_SECRET).
Usage: python fetch_articles_v5_2_patents.py [--backfill]
No third-party packages. Patents remain pending and are never auto-published.
"""
import base64
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
import fetch_articles_v5_2 as base

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / 'data' / 'review_queue.json'
QUERIES = [
 ('Foaming Technology','(ti=polymethylpentene and ti=foam)'),
 ('Foaming Technology','(ti=fluoropolymer and ti=foam)'),
 ('Foaming Technology','(ti=foamed and ti=cable)'),
 ('448G Interconnect','(ti=twinax and ti=cable)'),
 ('448G Interconnect','(ti=high-speed and ti=connector)'),
 ('Low Dk/Df Materials','(ti=dielectric and ti=polymer)'),
 ('Foaming Technology','(ti=polymethylpentene and ti=foam and pn=CN*)'),
 ('Foaming Technology','(ti=fluoropolymer and ti=foam and pn=CN*)'),
 ('Foaming Technology','(ti=foamed and ti=cable and pn=CN*)'),
 ('448G Interconnect','(ti=connector and ti=high-speed and pn=CN*)'),
]

def token(key, secret):
    credentials = base64.b64encode(f'{key}:{secret}'.encode()).decode()
    req = urllib.request.Request('https://ops.epo.org/3.2/auth/accesstoken',
        data=b'grant_type=client_credentials', headers={
        'Authorization':'Basic '+credentials,
        'Content-Type':'application/x-www-form-urlencoded'})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)['access_token']

def search(access, cql):
    url = 'https://ops.epo.org/3.2/rest-services/published-data/search/biblio?q=' + urllib.parse.quote(cql)
    req = urllib.request.Request(url, headers={'Authorization':'Bearer '+access,
        'Accept':'application/xml', 'X-OPS-Range':'1-20'})
    with urllib.request.urlopen(req, timeout=45) as res:
        return ET.fromstring(res.read())

def first_text(node, name):
    for el in node.iter():
        if el.tag.split('}')[-1] == name and el.text:
            return el.text.strip()
    return ''

def records_from_xml(root, category):
    records=[]
    for item in root.iter():
        if item.tag.split('}')[-1] != 'exchange-document':
            continue
        title = first_text(item,'invention-title')
        number = item.attrib.get('doc-number','')
        country = item.attrib.get('country','')
        kind = item.attrib.get('kind','')
        if not title or not number:
            continue
        publication = f'{country}{number}{kind}'
        date_raw = first_text(item,'date')
        date = f'{date_raw[:4]}-{date_raw[4:6]}-{date_raw[6:8]}' if re.fullmatch(r'\d{8}',date_raw) else ''
        records.append({'type':'Patent','category':category,'title_original':title,
            'title_en':title,'language':'en','date':date,'source':'EPO OPS',
            'publication_number':publication,'url':'https://worldwide.espacenet.com/patent/search?q='+urllib.parse.quote(publication),
            'summary_en':'','key_takeaway_en':'','review_status':'pending',
            'relevance':'Needs Review','technical_relevance':'Needs Review',
            'discovery_source':'EPO OPS bibliographic search',
            'screening_note':'Patent title metadata only; verify publication and family in Espacenet.'})
    return records

def main():
    base.main()
    sources = {
      'CNIPA Patent Search and Analysis': 'https://english.cnipa.gov.cn/col/col2674/index.html',
      'CNIPA Examination Information': 'https://cpquery.cponline.cnipa.gov.cn/user/login',
      'WIPO PATENTSCOPE': 'https://patentscope.wipo.int/search/zh/search.jsf',
      'EPO Espacenet': 'https://worldwide.espacenet.com/',
    }
    path = ROOT / 'data' / 'patent_search_sources.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'sources':sources, 'note':'Manual search portals; no automated CNIPA or WIPO API integration.'},ensure_ascii=False,indent=2),encoding='utf-8')
    print('China patent search portals saved:',path)
    key, secret = os.getenv('EPO_OPS_KEY'), os.getenv('EPO_OPS_SECRET')
    if not key or not secret:
        print('Patent collection SKIPPED: configure EPO_OPS_KEY and EPO_OPS_SECRET as GitHub Actions secrets.')
        return
    try:
        access = token(key, secret)
    except Exception as e:
        print('EPO OPS authentication failed:',e)
        return
    payload = json.loads(QUEUE.read_text(encoding='utf-8'))
    existing = payload.get('records',[])
    seen = {str(r.get('publication_number','')).upper() for r in existing if r.get('publication_number')}
    added=0
    for category,cql in QUERIES:
        try:
            for rec in records_from_xml(search(access,cql),category):
                pid=rec['publication_number'].upper()
                if pid not in seen:
                    existing.append(rec);seen.add(pid);added+=1
            print('Patent query OK:',cql)
        except Exception as e:
            print('Patent query failed:',cql,str(e))
    payload['records']=existing
    payload['total']=len(existing)
    payload['updated_at']=datetime.now(timezone.utc).isoformat()
    QUEUE.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'EPO OPS patents added: {added}; pending total: {len(existing)}; no auto-publication.')

if __name__=='__main__':
    main()

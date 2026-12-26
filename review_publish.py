"""Technology Scouting Radar: explicit review/publish utility.
Usage:
  python review_publish.py --list-patents
  python review_publish.py --approve CN111019247A
  python review_publish.py --reject CN111019247A
Only explicit --approve publishes; no network access or dependencies.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / 'data' / 'review_queue.json'
PUBLIC = ROOT / 'data' / 'records.json'

def load(path):
    if not path.exists():
        raise FileNotFoundError(f'Missing {path}; run the collector first')
    obj = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(obj,dict) or not isinstance(obj.get('records'),list):
        raise ValueError(f'Invalid JSON schema in {path}')
    return obj

def key(item):
    return str(item.get('publication_number') or item.get('doi') or item.get('url') or '').strip().upper()

def save(path,obj):
    obj['total'] = len(obj['records'])
    obj['updated_at'] = datetime.now(timezone.utc).isoformat()
    temp = path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(path)

def main():
    ap = argparse.ArgumentParser(description='Manually approve/reject a specific patent')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--list-patents',action='store_true')
    g.add_argument('--approve',metavar='PUBLICATION_NUMBER')
    g.add_argument('--reject',metavar='PUBLICATION_NUMBER')
    args = ap.parse_args()
    queue = load(QUEUE)
    if args.list_patents:
        for r in queue['records']:
            if r.get('type') == 'Patent':
                print(key(r), '|', r.get('review_status','pending'), '|', r.get('title_en',''))
        return
    number = (args.approve or args.reject).strip().upper()
    found = [r for r in queue['records'] if r.get('type')=='Patent' and key(r)==number]
    if len(found)!=1:
        raise ValueError(f'Expected one pending patent with number {number}; found {len(found)}')
    rec = found[0]
    if args.reject:
        rec['review_status']='rejected'
        rec['reviewed_at']=datetime.now(timezone.utc).isoformat()
        save(QUEUE,queue)
        print('Rejected (not published):',number)
        return
    public=load(PUBLIC)
    if any(key(r)==number for r in public['records']):
        print('Already published:',number)
        return
    if not rec.get('title_en') or not rec.get('url'):
        raise ValueError('Patent must have title_en and url before approval')
    approved=dict(rec)
    approved['review_status']='approved'
    approved['reviewed_at']=datetime.now(timezone.utc).isoformat()
    approved['relevance']='High' if number=='CN111019247A' else approved.get('relevance','Needs Review')
    approved['technical_relevance']=approved['relevance']
    # Save public first, so a failed queue update cannot lose the approved item.
    public['records'].append(approved)
    save(PUBLIC,public)
    queue['records']=[r for r in queue['records'] if not (r.get('type')=='Patent' and key(r)==number)]
    save(QUEUE,queue)
    print('Approved and published:',number)
    print('Public records:',len(public['records']),'| Pending records:',len(queue['records']))

if __name__=='__main__':
    try: main()
    except (ValueError,FileNotFoundError,json.JSONDecodeError) as e:
        print('ERROR:',e,file=sys.stderr)
        sys.exit(1)

"""Technology Scouting Radar V4.1 - technical relevance filtering.
Run: python fetch_articles_v4.py
No third-party packages. All newly discovered items go to review queue.
News uses Google News public RSS search (not direct supplier feeds), so availability,
coverage, publication dates and source attribution must be reviewed.
"""
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
ARCHIVE = ROOT / 'archive'
TODAY = datetime.now(timezone.utc).date()
START = TODAY - timedelta(days=730)
NOW = lambda: datetime.now(timezone.utc).isoformat()
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; TechnologyScoutingRadar/4.1; public metadata monitor)'}

# Narrow searches combine an organization with an engineering subject.
NEWS_SEARCHES = [
 ('NVIDIA', 'Customer Technology Roadmap', 'NVIDIA (NVLink OR interconnect OR networking OR 800G OR 1.6T)'),
 ('Meta', 'Customer Technology Roadmap', 'Meta (data center OR OCP OR AI networking OR optical interconnect)'),
 ('TE Connectivity', '448G Interconnect', '"TE Connectivity" (high speed connector OR twinax OR 224G OR 448G)'),
 ('Amphenol', '448G Interconnect', 'Amphenol (224G OR 448G OR high speed connector OR twinax)'),
 ('Molex', '448G Interconnect', 'Molex (224G OR 448G OR high speed interconnect)'),
 ('Samtec', '448G Interconnect', 'Samtec (224G OR 448G OR twinax OR high speed cable)'),
 ('Daikin', 'Foaming Technology', 'Daikin (FEP OR PFA OR fluoropolymer) (foam OR extrusion OR dielectric)'),
 ('Chemours', 'Foaming Technology', 'Chemours (FEP OR PFA OR Teflon) (foam OR extrusion OR dielectric)'),
 ('Zhejiang Yonghe', 'Foaming Technology', '(永和 OR Yonghe) (FEP OR PFA OR 氟聚合物 OR 发泡)'),
 ('AGC', 'Low Dk/Df Materials', 'AGC (Fluon OR FEP OR PFA OR fluoropolymer) dielectric'),
]
PAPERS = [
 ('448G Interconnect','224G PAM4 connector signal integrity',r'connector|interconnect|twinax|cable',r'224\s*g|448\s*g|pam4|signal integrity|crosstalk'),
 ('Low Dk/Df Materials','low dielectric loss polymer high frequency',r'polymer|fluoropolymer|fep|pfa|ptfe|pmp|lcp|cyclic olefin',r'dielectric|permittivity|loss tangent'),
 ('Dk/Df Testing','microwave dielectric permittivity resonator measurement',r'dielectric|permittivity|loss tangent',r'measur|resonator|characteriz|vna'),
 ('Foaming Technology','FEP PFA physical foaming extrusion',r'fep|pfa|fluoropolymer',r'foam|microcellular|nucleat'),
]

# Transparent heuristic scoring, not an AI judgment or verified technical assessment.
FINANCE = re.compile(r'\b(stock|stocks|shares|share price|price target|buy rating|sell rating|dividend|earnings|investor|market cap|analyst rating|no.brainer buy|nasdaq|nyse)\b|股价|股票|市值|财报|投资评级', re.I)
TECH = {
 'Customer Technology Roadmap': [r'\b(nvlink|serdes|ethernet|switch|networking|optical|interconnect|800g|1\.6t|gpu cluster|ai infrastructure|data.center)\b|数据中心|光互连|高速网络'],
 '448G Interconnect': [r'\b(224g|448g|pam4|twinax|connector|socket|serdes|flyover|crosstalk|signal integrity|insertion loss|high.speed cable|coaxial)\b|连接器|高速线缆|串扰|插损'],
 'Low Dk/Df Materials': [r'\b(low.loss|low.dk|low.df|dielectric|permittivity|loss tangent|lcp|pmp|coc|ptfe|fep|pfa|fluoropolymer)\b|低介电|介电损耗|氟聚合物'],
 'Dk/Df Testing': [r'\b(dielectric measurement|dielectric characterization|permittivity measurement|resonator|vna|loss tangent|split.post)\b|介电测试|谐振器|介电测量'],
 'Foaming Technology': [r'\b(fep|pfa|fluoropolymer|ptfe|nitrogen|co2|microcellular|foamed dielectric|foam extrusion|physical foaming)\b|发泡|氮气|泡孔|挤出'],
}
CORE = re.compile(r'224g|448g|pam4|twinax|serdes|signal integrity|connector|socket|fep|pfa|fluoropolymer|loss tangent|dielectric measurement|microcellular|physical foaming|低介电|连接器|氟聚合物|发泡挤出',re.I)
STRONG_FOAM = re.compile(r'(fep|pfa|fluoropolymer|氟聚合物).{0,90}(foam|microcellular|发泡|泡孔)|(foam|microcellular|发泡).{0,90}(fep|pfa|fluoropolymer|氟聚合物)',re.I)

def assess(r):
    title=str(r.get('title_original',''))
    if FINANCE.search(title):return 0,'Excluded','financial/investment headline'
    company=r.get('monitored_company','')
    category=r.get('category','')
    # Customer roadmaps are separate from connector/component technologies.
    if company in ('NVIDIA','Meta'):
        category='Customer Technology Roadmap'
    if r.get('type')=='Research Paper':
        # Existing Crossref title filters are still preliminary.
        score=65 if CORE.search(title) else 40
    elif category=='Customer Technology Roadmap':
        score=58 if re.search(TECH[category][0],title,re.I) else 25
        if CORE.search(title):score+=20
    elif category=='Foaming Technology':
        score=90 if STRONG_FOAM.search(title) else (48 if CORE.search(title) else 15)
    else:
        score=72 if CORE.search(title) else 20
        if re.search(TECH.get(category,['a^'])[0],title,re.I):score+=10
    score=min(100,score)
    level='High' if score>=85 else 'Medium' if score>=60 else 'Low' if score>=40 else 'Excluded'
    r['category']=category
    return score,level,'title-based heuristic; source content not yet verified'

def screened(r):
    score,level,reason=assess(r)
    r['relevance_score']=score;r['relevance']=level;r['screening_note']=reason
    return level!='Excluded'

def read(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')

def key(r):
    return str(r.get('doi') or r.get('patent_number') or r.get('url') or r.get('title_original') or '').strip().casefold()

def base_record(title, url, published, source, category, kind, language='en'):
    return {'type':kind,'category':category,'title_original':title,'title_en':title if language=='en' else '',
            'language':language,'date':published,'source':source,'url':url,'summary_en':'',
            'key_takeaway_en':'','review_status':'pending','relevance':'Needs Review'}

def get_url(url):
    req=urllib.request.Request(url,headers=HEADERS)
    with urllib.request.urlopen(req,timeout=25) as response:
        return response.read()

def news_items(company, category, query):
    url='https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':query+' when:30d','hl':'en-US','gl':'US','ceid':'US:en'})
    root=ET.fromstring(get_url(url))
    found=[]
    for item in root.findall('./channel/item')[:25]:
        title=(item.findtext('title') or '').strip()
        link=(item.findtext('link') or '').strip()
        source_node=item.find('source')
        publisher=source_node.text.strip() if source_node is not None and source_node.text else 'Google News indexed source'
        raw=item.findtext('pubDate') or ''
        try: published=parsedate_to_datetime(raw).date()
        except (ValueError, TypeError): continue
        if not title or not link or published>TODAY or published<TODAY-timedelta(days=35): continue
        # Google News search may return false positives; do not auto-approve.
        language='zh' if re.search('[\u4e00-\u9fff]',title) else 'en'
        r=base_record(title,link,published.isoformat(),publisher,category,'Industry News',language)
        r['monitored_company']=company
        r['discovery_source']='Google News RSS (search index, not official company feed)'
        found.append(r)
    return found

def crossref_date(item):
    for field in ('published','published-online','published-print'):
        p=(item.get(field) or {}).get('date-parts') or []
        if not p or not p[0]: continue
        try:
            a=p[0]; d=date(int(a[0]),int(a[1]) if len(a)>1 else 1,int(a[2]) if len(a)>2 else 1)
            if START<=d<=TODAY:return d.isoformat()
        except (ValueError,TypeError,OverflowError):pass
    return None

def paper_items(category, query, p1, p2):
    params=urllib.parse.urlencode({'query.bibliographic':query,'rows':25,'sort':'published','order':'desc',
       'filter':f'from-pub-date:{START},until-pub-date:{TODAY}'})
    payload=json.loads(get_url('https://api.crossref.org/works?'+params))
    found=[]
    for item in payload.get('message',{}).get('items',[]):
        title=' '.join((item.get('title') or [''])[:1]).strip()
        d=crossref_date(item)
        if not title or not d or not re.search(p1,title,re.I) or not re.search(p2,title,re.I):continue
        doi=item.get('DOI','')
        url='https://doi.org/'+urllib.parse.quote(doi,safe='/') if doi else item.get('URL','')
        r=base_record(title,url,d,item.get('publisher','Crossref'),category,'Research Paper')
        r['doi']=doi;r['discovery_source']='Crossref API';found.append(r)
    return found

def main():
    DATA.mkdir(exist_ok=True); ARCHIVE.mkdir(exist_ok=True)
    try:
        existing=read(DATA/'records.json',{'records':[]}).get('records',[])
        old_pending=read(DATA/'review_queue.json',{'records':[]}).get('records',[])
        manual=read(ROOT/'manual_sources.json',[])
        if not isinstance(manual,list):raise ValueError('manual_sources.json must be a list')
    except (OSError,ValueError) as exc:
        print('Input error, no changes:',exc);return
    approved={key(r):r for r in existing if isinstance(r,dict) and key(r) and r.get('review_status')=='approved'}
    pending={key(r):r for r in old_pending if isinstance(r,dict) and key(r) and key(r) not in approved and screened(r)}
    successes=0
    for company,category,query in NEWS_SEARCHES:
        print('News:',company,flush=True)
        try:
            for r in news_items(company,category,query):
                if screened(r) and key(r) and key(r) not in approved and key(r) not in pending:pending[key(r)]=r
            successes+=1
        except Exception as exc:print('  News request failed:',exc)
        time.sleep(.4)
    for category,query,p1,p2 in PAPERS:
        print('Papers:',category,flush=True)
        try:
            for r in paper_items(category,query,p1,p2):
                if screened(r) and key(r) and key(r) not in approved and key(r) not in pending:pending[key(r)]=r
            successes+=1
        except Exception as exc:print('  Paper request failed:',exc)
        time.sleep(.4)
    for r in manual:
        if not isinstance(r,dict) or not all(r.get(x) for x in ('title_original','url','date','source','category','type')):continue
        if not str(r['url']).startswith(('https://','http://')):continue
        k=key(r)
        if not k:continue
        item=base_record(r['title_original'],r['url'],r['date'],r['source'],r['category'],r['type'],
                         'zh' if re.search('[\u4e00-\u9fff]',r['title_original']) else 'en')
        item.update(r)
        if item.get('review_status')=='approved':approved[k]=item;pending.pop(k,None)
        elif k not in approved and screened(item):pending[k]=item
    if not successes and not manual:
        print('All remote sources failed. Existing data left unchanged.');return
    approved_list=sorted(approved.values(),key=lambda r:r.get('date',''),reverse=True)
    pending_list=sorted(pending.values(),key=lambda r:r.get('date',''),reverse=True)
    write(DATA/'records.json',{'updated_at':NOW(),'total':len(approved_list),'records':approved_list})
    write(DATA/'review_queue.json',{'updated_at':NOW(),'total':len(pending_list),'records':pending_list})
    y,w,_=TODAY.isocalendar();week=f'{y}-W{w:02d}'
    archive_path=ARCHIVE/(week+'.json')
    prior=read(archive_path,{'records':[]})
    weekly={key(r):r for r in prior.get('records',[]) if isinstance(r,dict) and key(r) and r.get('review_status')=='approved'}
    # Archive approved items in the current weekly snapshot, preserving prior snapshots.
    weekly.update({key(r):r for r in approved_list if key(r) and r.get('date','') >= (TODAY-timedelta(days=7)).isoformat()})
    write(archive_path,{'week':week,'updated_at':NOW(),'records':list(weekly.values())})
    weeks=sorted(p.stem for p in ARCHIVE.glob('????-W??.json'))
    write(ARCHIVE/'index.json',{'weeks':weeks})
    print(f'Approved: {len(approved_list)}; pending review: {len(pending_list)}; successful requests: {successes}')
    print('Pending by relevance:', {level:sum(r.get('relevance')==level for r in pending_list) for level in ('High','Medium','Low')})
    print('Updated data/records.json, data/review_queue.json, archive index and weekly snapshot.')
    print('News comes from a search aggregator, not verified official supplier feeds. Patents/WeChat require manual import.')

if __name__=='__main__':main()

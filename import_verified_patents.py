"""Import five source-linked patent candidates into Technology Scouting Radar.
Run from repository root: python import_verified_patents.py
Keeps all existing records; patents remain pending review, not published.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

PATENTS = [
 ('CN111019247A','Foaming material, preparation method thereof and foaming product','Foaming Technology','TPX/PMP','TPX-containing formulation and supercritical foaming; check claims for precise material/process scope.','2020-04-17'),
 ('CN118240261A','4-Methyl-1-pentene resin foam and process for producing the same','Foaming Technology','TPX/PMP','4-methyl-1-pentene resin foam and preparation method; check whether processing is applicable to current TPX trials.','2024-06-25'),
 ('CN110964278A','一种物理发泡氟化物电缆料及其制备方法','Foaming Technology','Fluoropolymer','Physical foaming fluoropolymer cable compound; abstract describes boron nitride nucleating agent.','2020-04-07'),
 ('CN1639254A','Resin composition, its preparation method and foam insulated electric wire','Foaming Technology','Fluoropolymer','Fluororesin composition with fine-cell foam insulation application; check claims and family.','2005-07-13'),
 ('CN103665679A','Foamed resin molded product, foamed insulated wire, cable and method of manufacturing foamed resin molded product','Foaming Technology','Fluoropolymer','Foamed insulation wire/cable process; review resin composition and manufacturing conditions.','2014-03-26'),
]

def main():
    root=Path(__file__).resolve().parent
    path=root/'data'/'review_queue.json'
    path.parent.mkdir(exist_ok=True)
    data=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'records':[]}
    records=data.setdefault('records',[])
    approved=root/'data'/'records.json'
    published=json.loads(approved.read_text(encoding='utf-8')).get('records',[]) if approved.exists() else []
    known={str(r.get('publication_number','')).upper() for r in records+published if isinstance(r,dict)}
    added=0
    for number,title,category,material,summary,date in PATENTS:
        if number in known: continue
        records.append({'type':'Patent','category':category,'title_original':title,'title_en':title,
            'language':'zh' if any(ord(c)>127 for c in title) else 'en',
            'date':date,'source':'Google Patents','publication_number':number,
            'url':f'https://patents.google.com/patent/{number}/zh',
            'summary_en':summary,'key_takeaway_en':'','material_system':material,
            'review_status':'pending','relevance':'Needs Review','technical_relevance':'Needs Review',
            'discovery_source':'Google Patents public patent page',
            'screening_note':'Source-linked candidate; publication/claims and legal status require manual verification.'})
        added+=1
    data['total']=len(records)
    data['updated_at']=datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Imported {added} patent candidates. Pending total: {len(records)}. Approved records unchanged.')

if __name__=='__main__':main()

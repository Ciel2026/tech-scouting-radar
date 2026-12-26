"""Technology Radar V5.1: V5 collection plus abstract-aware, explainable screening.
Requires fetch_articles_v5.py and fetch_articles_v4_1.py in the same directory.
Usage: python fetch_articles_v5_1.py [--backfill]
No third-party packages. Never auto-approves or publishes records.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
import fetch_articles_v5 as v5

ROOT = Path(__file__).resolve().parent
QUEUE = ROOT / 'data' / 'review_queue.json'

RULES = {
 '448G Interconnect': {
  'core': [r'224\s*g|448\s*g|112\s*g|pam4|serdes|twinax|signal integrity|insertion loss|return loss|crosstalk|high.speed (?:electrical )?(?:connector|interconnect)|flyover cable'],
  'context': [r'connector|socket|cable|electrical|interconnect|channel|transmission line|backplane|data center'],
  'reject': [r'military connector market|ev connector market|market size|market forecast|stock price']},
 'Low Dk/Df Materials': {
  'core': [r'low[ -]?(?:dielectric|loss|dk|df)|loss tangent|dissipation factor|dielectric loss|low permittivity|low dielectric constant'],
  'context': [r'polymer|resin|fluoropolymer|fep|pfa|ptfe|pmp|cyclic olefin|\bcoc\b|\blcp\b|phthalonitrile|cable|insulation|microwave|high.frequency'],
  'reject': [r'energy storage|supercapacitor|battery electrode|high dielectric constant for capacitors|water treatment']},
 'Dk/Df Testing': {
  'core': [r'dielectric (?:measurement|characterization|testing)|permittivity measurement|loss tangent measurement|split.post|resonator|coaxial (?:line|probe)|quasi.optical|free.space measurement|transmission.line method'],
  'context': [r'frequency|ghz|microwave|millimeter.wave|dielectric|permittivity|loss tangent|vna|metrology|uncertainty'],
  'reject': [r'inkjet printing|curing mechanism|water treatment']},
 'Foaming Technology': {
  'core': [r'foam(?:ing|ed)?|microcellular|gas.assisted extrusion|supercritical (?:co2|carbon dioxide)|nitrogen foaming'],
  'context': [r'polymer|fluoropolymer|fep|pfa|ptfe|extrusion|insulation|cable|dielectric|cell size|nucleation|\bn2\b|\bco2\b'],
  'reject': [r'fly ash|geopolymer|humic acid|water treatment|wastewater|ceramic membrane']},
 'Customer Technology Roadmap': {
  'core': [r'nvlink|serdes|co.packaged optics|optical interconnect|800g|1\.6t|data.center interconnect|networking architecture'],
  'context': [r'nvidia|meta|ai cluster|data center|ethernet|switch|optical|network'],
  'reject': [r'stock|share price|market forecast|investment rating']}
}
GENERAL_REJECT = [r'market size|market forecast|market report|stock|shares|price target|buy rating|analyst rating|fundraising|venture capital']
MATERIALS = {'FEP':r'\bfep\b', 'PFA':r'\bpfa\b', 'PTFE':r'\bptfe\b', 'PMP/TPX':r'\bpmp\b|\btpx\b', 'COC':r'\bcoc\b|cyclic olefin', 'LCP':r'\blcp\b|liquid crystal polymer', 'PVDF':r'\bpvdf\b', 'Phthalonitrile':r'phthalonitrile'}
PROCESSES = {'Physical Foaming':r'physical foam|gas.assisted foam|nitrogen foam|co2 foam', 'Microcellular Foaming':r'microcellular', 'Extrusion':r'extrusion|extrud', 'Resonator Measurement':r'resonator|split.post', 'Coaxial Measurement':r'coaxial', 'Quasi-optical Measurement':r'quasi.optical|free.space'}
PROPERTIES = {'Dk/Permittivity':r'permittivity|dielectric constant|\bdk\b', 'Df/Loss Tangent':r'loss tangent|dissipation factor|dielectric loss|\bdf\b', 'Signal Integrity':r'signal integrity|insertion loss|return loss|crosstalk', 'Foam Cell Structure':r'cell size|cell density|foam morphology'}

def matches(patterns, text):
    return sum(bool(re.search(p, text, re.I)) for p in patterns)

def labels(mapping, text):
    return [name for name, pattern in mapping.items() if re.search(pattern, text, re.I)]

def screen(record):
    title = str(record.get('title_original') or record.get('title_en') or '')
    abstract = str(record.get('abstract_original') or record.get('summary_en') or '')
    category = record.get('category')
    rules = RULES.get(category)
    text = title + ' ' + abstract
    if not rules:
        record['screening_reason'] = 'No technical screening rules for this category; manual review required.'
        return record
    title_core = matches(rules['core'], title)
    abstract_core = matches(rules['core'], abstract)
    context = matches(rules['context'], text)
    excluded = matches(rules['reject'] + GENERAL_REJECT, text)
    if excluded:
        score = 10
        reason = 'Excluded by non-target application, market/investment, or domain-specific negative terms.'
        level = 'Excluded'
    elif not title_core and not abstract_core:
        score = 25
        reason = 'No core technical concept found in title or available abstract.'
        level = 'Low'
    elif not context:
        score = 35
        reason = 'Core keyword found, but no matching material, process, test, or application context.'
        level = 'Low'
    else:
        score = min(95, 40 + 22 * bool(title_core) + 14 * bool(abstract_core) + 12 * min(context, 2))
        level = 'High' if score >= 85 else 'Medium' if score >= 60 else 'Low'
        reason = f'Core match in title={bool(title_core)}, abstract={bool(abstract_core)}; context matches={context}.'
    if not abstract:
        reason += ' Abstract unavailable; provisional title-based assessment.'
    record.update({'relevance_score':score, 'relevance':level,
        'screening_note':'V5.1 rule-based title/abstract assessment; source content not independently verified',
        'screening_reason':reason,
        'materials':labels(MATERIALS,text), 'processes':labels(PROCESSES,text),
        'properties':labels(PROPERTIES,text),
        'technical_relevance':level})
    return record

def main():
    # Preserve V5 news and academic collection, including --backfill behavior.
    v5.main()
    if not QUEUE.exists():
        print('No review queue found; screening skipped.')
        return
    payload = json.loads(QUEUE.read_text(encoding='utf-8'))
    records = payload.get('records', [])
    for r in records:
        if isinstance(r, dict):
            screen(r)
    payload['updated_at'] = datetime.now(timezone.utc).isoformat()
    payload['total'] = len(records)
    QUEUE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    counts = {k:sum(r.get('relevance') == k for r in records if isinstance(r,dict)) for k in ('High','Medium','Low','Excluded')}
    print('V5.1 abstract-aware screening completed:', counts)
    print('Existing candidates retained for audit; excluded items are flagged, not deleted or published.')

if __name__ == '__main__':
    main()

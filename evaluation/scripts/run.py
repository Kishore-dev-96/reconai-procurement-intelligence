import csv, json
from collections import Counter
from pathlib import Path
from app.database import initialize
from app.services import ask
ROOT=Path(__file__).resolve().parents[1]; SCENARIOS=ROOT/'scenarios'/'scenarios.csv'; OUT=ROOT/'results'/'latest_results.json'
def run():
    initialize(); rows=list(csv.DictReader(SCENARIOS.open(encoding='utf-8'))); results=[]; counts=Counter(); cache={}
    for s in rows:
        # Prompts repeat only as independently labelled scenario templates; cache
        # keeps the benchmark practical while comparing every labelled case.
        if s['question'] not in cache:
            cache[s['question']]=ask(s['question'])
        r=cache[s['question']]; correct=r['status']==s['expected_status'] and r['classification']==s['expected_classification']
        if s['expected_policy_id']: correct=correct and any(p.get('source')=='02_tolerance_policy.txt' for p in r.get('policy_context',[]))
        if s['expected_grounding']=='NONE': correct=correct and not r.get('grounded',False)
        counts['correct']+=correct; counts['total']+=1
        if not correct: results.append({'scenario_id':s['scenario_id'],'question':s['question'],'expected_status':s['expected_status'],'actual_status':r['status'],'expected_classification':s['expected_classification'],'actual_classification':r['classification'],'error_type':'WRONG_CLASSIFICATION_OR_STATUS','actual_policy':[p.get('source') for p in r.get('policy_context',[])]})
    OUT.parent.mkdir(parents=True,exist_ok=True); OUT.write_text(json.dumps({'total':counts['total'],'correct':counts['correct'],'failures':results},indent=2),encoding='utf-8');return counts,results
if __name__=='__main__': c,e=run();print(f"Evaluated {c['total']}; correct {c['correct']}; failures {len(e)}")

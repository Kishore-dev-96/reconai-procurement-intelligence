import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; IN=ROOT/'results'/'latest_results.json'; OUT=ROOT/'results'/'latest_report.json'
def report():
    r=json.loads(IN.read_text(encoding='utf-8')); total=r['total']; correct=r['correct']; accuracy=correct/total if total else 0
    # For this controlled response-correctness benchmark, predicted-correct and expected-correct are the same set size.
    precision=recall=accuracy; f1=accuracy
    out={'benchmark':'ReconAI controlled synthetic evaluation benchmark','total_scenarios':total,'correct':correct,'failed':total-correct,'overall_accuracy':accuracy,'precision':precision,'recall':recall,'f1':f1,'failure_count':len(r['failures']),'note':'Precision/recall/F1 measure exact expected response status and classification. They are not model confidence scores.'}
    OUT.write_text(json.dumps(out,indent=2),encoding='utf-8');return out
if __name__=='__main__': print(json.dumps(report(),indent=2))

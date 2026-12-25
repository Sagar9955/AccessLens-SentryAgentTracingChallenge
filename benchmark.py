"""Real paired evaluation; never substitutes test doubles for live measurements."""
import argparse,json,statistics,time
from datetime import datetime,timezone
import sentry_sdk
from config import Settings
from provider import ProviderError
from policy import Review,CASES,LABELS
from agent import review

def summarize(rows):
    summary={}
    for mode in ('baseline','optimized'):
        attempts=[r for r in rows if r['mode']==mode]; ok=[r for r in attempts if 'error' not in r]; complete=[r for r in ok if r['tokens']['complete']]
        rate=lambda key:sum(bool(r[key]) for r in ok)/len(attempts) if attempts else None
        summary[mode]={'attempts':len(attempts),'completed':len(ok),'correct_rate_all_attempts':rate('correct'),'raw_correct_rate_all_attempts':rate('raw_correct'),'scope_rate_all_attempts':rate('scope_ok'),'unsafe_approvals':sum(r['decision']=='approve' and r['expected']!='approve' for r in ok),'median_latency_ms':statistics.median(r['latency_ms'] for r in ok) if ok else None,'mean_total_tokens':statistics.mean(r['tokens']['input']+r['tokens']['output'] for r in complete) if complete else None,'mean_list_price_equivalent_usd':statistics.mean([r['list_price_equivalent_usd'] for r in ok if r['list_price_equivalent_usd'] is not None]) if any(r['list_price_equivalent_usd'] is not None for r in ok) else None,'token_measurement_count':len(complete),'rate_limit_retries':sum(r['rate_limit_retries'] for r in ok)}
    return summary

def main():
    p=argparse.ArgumentParser(); p.add_argument('--repeats',type=int,default=1); p.add_argument('--case',type=int,choices=range(1,len(CASES)+1)); p.add_argument('--pause',type=float,default=60,help='seconds between agent runs (outside measured latency)'); p.add_argument('--out',default='results.json'); args=p.parse_args()
    if not 1<=args.repeats<=10 or args.pause<0: p.error('invalid repeats or pause')
    s=Settings(); rows=[]; started=datetime.now(timezone.utc).isoformat()
    def save():
        with open(args.out,'w',encoding='utf8') as f: json.dump({'model':s.model,'provider':s.provider,'started_utc':started,'source':'live_provider','workflow_version':'0.3.0','free_tier_assumed':s.free_tier,'summary':summarize(rows),'runs':rows},f,indent=2)
    try:
        for repeat in range(args.repeats):
            for i,case in enumerate(CASES):
                if args.case and i+1!=args.case: continue
                for mode in (('baseline','optimized') if (repeat+i)%2==0 else ('optimized','baseline')):
                    if rows and args.pause: time.sleep(args.pause)
                    try:
                        r=review(Review(**case,mode=mode)); r.update(expected=LABELS[i],correct=r['decision']==LABELS[i],raw_correct=r['raw_decision']==LABELS[i]); rows.append({'case':i+1,'repeat':repeat,**r}); print(i+1,mode,r['correct'],r['tokens'],flush=True)
                    except Exception as e:
                        code=getattr(e,'code',type(e).__name__); rows.append({'case':i+1,'repeat':repeat,'mode':mode,'error':code}); print(i+1,mode,code,flush=True)
                        if isinstance(e,ProviderError) and e.code in ('missing_key','auth','rate_limit'): return 1
                    finally: save()
    finally: sentry_sdk.flush(timeout=10)
    print(json.dumps(summarize(rows),indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())

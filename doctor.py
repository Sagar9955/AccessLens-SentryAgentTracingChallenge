"""Verify model availability, then optionally send a real traced agent review."""
import argparse,json,time,uuid
import sentry_sdk
from config import Settings
from provider import Provider,ProviderError
from agent import review
from policy import Review,CASES

def main():
    p=argparse.ArgumentParser(); p.add_argument('--trace',action='store_true'); p.add_argument('--conversation',action='store_true',help='Run two related reviews grouped under one session ID'); p.add_argument('--pause',type=float,default=60,help='Seconds between conversation reviews'); args=p.parse_args()
    if args.pause<0: p.error('--pause must be nonnegative')
    s=Settings(); print('Provider:',s.provider,'Model:',s.model,'Sentry configured:',bool(s.dsn))
    try:
        models=Provider(s).models(); ids={m['id'] for m in models.get('data',[])}
        if s.model not in ids: print('Configured model not listed. Available IDs:',sorted(ids)); return 1
        print('Model is listed by provider.')
        if args.conversation:
            conversation_id=uuid.uuid4().hex
            print('Conversation ID:',conversation_id,flush=True)
            for turn,case in enumerate((CASES[0],CASES[4]),1):
                if turn>1: time.sleep(args.pause)
                result=review(Review(**case,mode='optimized',conversation_id=conversation_id))
                print(json.dumps({'turn':turn,'request':case,**result},indent=2),flush=True)
            sentry_sdk.flush(timeout=10)
            print('Open Sentry > Explore > Agents > Conversations and search for the conversation ID. Verify that both trace IDs are grouped there.')
        elif args.trace:
            print(json.dumps(review(Review(**CASES[0],mode='optimized')),indent=2))
            sentry_sdk.flush(timeout=10); print('Check the returned trace ID in Sentry; flush alone does not confirm ingestion.')
        return 0
    except ProviderError as e:
        print(e.code, str(e)); return 1
if __name__=='__main__': raise SystemExit(main())

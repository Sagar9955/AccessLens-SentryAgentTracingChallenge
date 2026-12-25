from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import sentry_sdk
from agent import review
from config import Settings
from policy import Review, CASES
from provider import ProviderError

app=FastAPI(title='AccessLens AI',version='0.5.0')
app.mount('/assets',StaticFiles(directory=Path(__file__).parent/'static'/'assets'),name='assets')
@app.get('/')
def home(): return FileResponse(Path(__file__).parent/'static'/'index.html')
@app.get('/api/cases')
def cases(): return CASES
@app.get('/api/health')
def health():
    s=Settings(); return {'status':'ok','model':s.model,'provider':s.provider,'api_key_configured':bool(s.key),'sentry_configured':bool(s.dsn),'free_tier_assumed':s.free_tier}
@app.post('/api/review')
def run(request:Review):
    try: return review(request)
    except ProviderError as e:
        raise HTTPException(429 if e.code=='rate_limit' else 503 if e.code=='missing_key' else 502,detail={'code':e.code,'message':str(e)}) from None
    except Exception as e:
        sentry_sdk.capture_exception(e)
        raise HTTPException(502,'Agent request failed. Check server logs and Sentry.') from None

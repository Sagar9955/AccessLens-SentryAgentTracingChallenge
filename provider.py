"""OpenAI-compatible provider with bounded quota retries and safe errors."""
import time
import httpx
from config import Settings

class ProviderError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code=code

class Provider:
    def __init__(self, settings=None, client=None, sleep=time.sleep):
        self.settings=settings or Settings()
        self.client=client
        self.sleep=sleep
        self.last_retries=0

    def _request(self, method, path, payload=None):
        s=self.settings
        if not s.key: raise ProviderError('missing_key','Set GROQ_API_KEY in .env and restart.')
        self.last_retries=0
        def send(client):
            for attempt in range(2):
                try:
                    kwargs={'headers':{'Authorization':'Bearer '+s.key}}
                    if payload is not None: kwargs['json']=payload
                    r=client.request(method,s.base_url+path,**kwargs)
                except httpx.RequestError:
                    raise ProviderError('network','Could not reach the model provider.') from None
                if r.status_code==429 and attempt==0:
                    try: delay=float(r.headers.get('retry-after','10'))
                    except ValueError: delay=10
                    if 0<=delay<=60:
                        self.last_retries+=1; self.sleep(max(1,delay)); continue
                if r.status_code==429: raise ProviderError('rate_limit','Free quota reached. Check Groq Limits and retry later.')
                if r.status_code in (401,403): raise ProviderError('auth','Check your API key and model permissions.')
                if r.status_code>=400: raise ProviderError('http_'+str(r.status_code),'Provider rejected the request. Check model availability and request compatibility.')
                try: return r.json()
                except ValueError: raise ProviderError('invalid_response','Provider returned invalid JSON.') from None
        if self.client is not None: return send(self.client)
        with httpx.Client(timeout=45) as client: return send(client)

    def __call__(self,messages,tools,model):
        body={'model':model,'messages':messages,'max_completion_tokens':self.settings.max_completion_tokens}
        gpt_oss=self.settings.provider=='groq' and model in ('openai/gpt-oss-20b','openai/gpt-oss-120b')
        if gpt_oss:
            body['reasoning_effort']='low'
        if tools:
            body.update(tools=tools,tool_choice='required')
            if gpt_oss: body['parallel_tool_calls']=False
        else:
            # JSON schema and tool use cannot be combined on Groq.
            schema={'type':'object','properties':{
                'decision':{'type':'string','enum':['approve','deny','escalate']},
                'policy_id':{'type':'string'},
                'reason':{'type':'string'}},
                'required':['decision','policy_id','reason'],'additionalProperties':False}
            body['response_format']=(
                {'type':'json_schema','json_schema':{'name':'access_review','strict':True,'schema':schema}}
                if gpt_oss else {'type':'json_object'})
        return self._request('POST','/chat/completions',body)

    def models(self):
        return self._request('GET','/models')

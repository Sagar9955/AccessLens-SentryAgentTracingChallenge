import json
import httpx
import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from policy import Review,CASES,LABELS,execute,TOOLS,validate_evidence
from agent import review
from config import Settings
from provider import Provider,ProviderError
from main import app
from benchmark import summarize

# Offline test double; deliberately returns approve regardless of actual policy.
def fake_model(messages,tools,model):
    if tools:
        msg={'role':'assistant','content':None,'tool_calls':[{'id':str(i),'type':'function','function':{'name':d['function']['name'],'arguments':'{}'}} for i,d in enumerate(tools)]}
    else:
        p=json.loads(messages[-1]['content'])['evidence']['search_policy']
        msg={'role':'assistant','content':json.dumps({'decision':'approve','policy_id':p['id'],'reason':'test double'})}
    return {'model':model,'choices':[{'message':msg,'finish_reason':'stop'}],'usage':{'prompt_tokens':100,'completion_tokens':20}}

def test_retrieval():
    for case in CASES:
        b=execute('search_policy',Review(**case,mode='baseline')); o=execute('search_policy',Review(**case))
        assert not b['active'] and o['active'] and o['environment']==case['environment']
        assert len(json.dumps(b))>len(json.dumps(o))

@pytest.mark.parametrize('case,label',list(zip(CASES,LABELS)))
def test_guard_against_labels(case,label):
    r=Review(**case); e={n:execute(n,r) for n in TOOLS}
    assert validate_evidence(r,e,{'decision':label,'policy_id':e['search_policy']['id']}) is None

def test_review():
    r=review(Review(**CASES[1]),fake_model)
    assert r['decision']=='approve' and r['scope_ok'] and r['evidence_complete'] and r['model_calls']==2 and r['tokens']['input']==200 and len(r['tool_calls'])==4
    assert len(r['trace_id'])==32

def test_guard_vs_baseline():
    r=review(Review(**CASES[0]),fake_model); b=review(Review(**CASES[0],mode='baseline'),fake_model)
    assert r['raw_decision']=='approve' and r['decision']=='escalate' and r['guard']=='decision_conflict'
    assert b['decision']=='approve' and not b['scope_ok']

def test_invalid_request():
    with pytest.raises(ValidationError): Review(**{**CASES[0],'days':0})
    assert TestClient(app).post('/api/review',json={**CASES[0],'days':0}).status_code==422

def test_health_and_ui():
    c=TestClient(app); assert c.get('/').status_code==200
    assert 'api_key_configured' in c.get('/api/health').json() and len(c.get('/api/cases').json())==7

def test_provider_retry():
    requests=[]; delays=[]
    def handler(req):
        requests.append(req)
        if len(requests)==1: return httpx.Response(429,headers={'retry-after':'2'})
        return httpx.Response(200,json={'choices':[]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        p=Provider(Settings(key='fake'),c,delays.append); assert p([],[{'type':'function','function':{'name':'get_employee'}}],'openai/gpt-oss-20b')=={'choices':[]}
        assert delays==[2] and p.last_retries==1
        body=json.loads(requests[1].content); assert body['parallel_tool_calls'] is False and body['reasoning_effort']=='low' and body['tool_choice']=='required' and 'response_format' not in body

def test_provider_missing_key():
    with pytest.raises(ProviderError,match='GROQ_API_KEY'): Provider(Settings(key='')).models()

def test_provider_auth_error_redacted():
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(401,text='secret'))) as c:
        with pytest.raises(ProviderError) as exc: Provider(Settings(key='secret'),c).models()
    assert exc.value.code=='auth' and 'secret' not in str(exc.value)

def test_missing_evidence():
    def no_tools(*a): return {'choices':[{'message':{'content':'{"decision":"approve","policy_id":"PROD-2026-04","reason":"fake"}'}}]}
    r=review(Review(**CASES[0]),no_tools); assert r['decision']=='escalate' and r['guard']=='missing_evidence' and not r['tokens']['complete'] and r['premature_stops']==2 and r['model_calls']==2 and r['raw_decision'] is None

def test_summary_failure_count():
    s=summarize([{'mode':'baseline','error':'rate_limit'}]); assert s['baseline']['correct_rate_all_attempts']==0 and s['baseline']['mean_total_tokens'] is None

def test_final_call_strict_schema_no_tools():
    def handler(req):
        body=json.loads(req.content)
        assert 'tools' not in body and 'tool_choice' not in body
        assert body['response_format']['type']=='json_schema'
        schema=body['response_format']['json_schema']
        assert schema['strict'] is True and schema['schema']['additionalProperties'] is False
        assert set(schema['schema']['required'])=={'decision','policy_id','reason'}
        return httpx.Response(200,json={'choices':[]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        Provider(Settings(key='fake'),c)([],[],'openai/gpt-oss-20b')

def test_user_reported_two_tools_then_premature_stop():
    rounds=[]
    def sequential(messages,tools,model):
        if not tools:
            data=json.loads(messages[-1]['content'])
            assert set(data['evidence'])==set(TOOLS)
            return {'choices':[{'message':{'content':json.dumps({'decision':'deny','policy_id':'PROD-2026-04','reason':'Analyst role is ineligible for production admin; exceeds 7 days.'})},'finish_reason':'stop'}],'usage':{'prompt_tokens':200,'completion_tokens':40}}
        names=[d['function']['name'] for d in tools]
        rounds.append(names)
        if len(rounds)==3:
            return {'choices':[{'message':{'content':'not JSON'},'finish_reason':'stop'}],'usage':{'prompt_tokens':100,'completion_tokens':10}}
        return fake_model(messages,tools[:1],model)
    r=review(Review(**CASES[0]),sequential)
    assert r['decision']=='deny' and r['raw_decision']=='deny' and r['guard'] is None
    assert r['evidence_complete'] and r['scope_ok'] and r['missing_tools']==[]
    assert r['premature_stops']==1 and r['model_calls']==6
    assert rounds[2]==rounds[3]==['search_policy','check_approvals']
    assert [e['tool'] for e in r['tool_calls']]==list(TOOLS)
    assert r['model_steps'][-1]['phase']=='final_decision'
    assert r['model_steps'][2]['tool_calls']==0
    assert r['tokens']['complete']

def test_baseline_and_optimized_both_require_complete_evidence():
    for mode in ('baseline','optimized'):
        def no_tools(*args): return {'choices':[{'message':{'content':'{"decision":"approve","policy_id":"GLOBAL-2024-01","reason":"fake"}'}}]}
        r=review(Review(**CASES[0],mode=mode),no_tools)
        assert r['decision']=='escalate' and r['guard']=='missing_evidence'
        assert set(r['missing_tools'])==set(TOOLS)

def test_invalid_final_does_not_approve():
    def invalid_final(messages,tools,model):
        if tools: return fake_model(messages,tools,model)
        return {'choices':[{'message':{'content':'not valid JSON'}}]}
    r=review(Review(**CASES[1]),invalid_final)
    assert r['decision']=='escalate' and r['guard']=='invalid_output' and r['evidence_complete']


def test_prebuilt_dashboard_assets():
    import re
    client=TestClient(app)
    html=client.get('/').text
    assets=re.findall(r'(?:src|href)="(/assets/[^"]+)"',html)
    assert any(a.endswith('.js') for a in assets)
    assert any(a.endswith('.css') for a in assets)
    assert all(client.get(a).status_code==200 for a in assets)

def test_conversations_group_ai_spans_without_leaking_to_model():
    """Actual SDK transaction serialization via a private, in-memory transport."""
    import sentry_sdk
    from sentry_sdk.transport import Transport
    class Capture(Transport):
        def capture_envelope(self,envelope):
            pass  # Never send test data to the network.
    captured=[]
    def before_send(event,hint):
        captured.append(event)
        return event
    client=sentry_sdk.Client(dsn='http://test@example.invalid/1',traces_sample_rate=1.0,
        default_integrations=False,transport=Capture,before_send_transaction=before_send)
    a='a'*32; b='b'*32
    def model(messages,tools,model):
        assert a not in json.dumps(messages) and b not in json.dumps(messages)
        return fake_model(messages,tools,model)
    try:
        with sentry_sdk.isolation_scope() as scope:
            scope.set_client(client)
            results=[review(Review(**CASES[0],conversation_id=a),model),
                     review(Review(**CASES[4],conversation_id=a),model),
                     review(Review(**CASES[1],conversation_id=b),model),
                     review(Review(**CASES[1]),model)]
        assert len(captured)==4, len(captured)
        assert len({r['trace_id'] for r in results})==4
        assert [r['conversation_id'] for r in results]==[a,a,b,None]
        for event,conversation_id in zip(captured,(a,a,b,None)):
            ai=[span for span in event['spans'] if span.get('op','').startswith('gen_ai.')]
            assert len(ai)==7, [span.get('op') for span in ai]
            assert all(span['data'].get('gen_ai.conversation.id')==conversation_id for span in ai)
    finally:
        client.close()

def test_invalid_conversation_id_rejected():
    with pytest.raises(ValidationError): Review(**CASES[0],conversation_id='my-personal-email@example.com')

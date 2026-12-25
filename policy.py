"""Synthetic records and deliberately faulty retrieval. No permission changes."""
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Review(BaseModel):
    model_config=ConfigDict(extra='forbid')
    employee: Literal['E100','E200','E300']
    environment: Literal['sandbox','production']
    permission: Literal['read','admin']
    days: int = Field(ge=1,le=365,strict=True)
    mode: Literal['baseline','optimized']='optimized'
    # Optional opaque ID of the review session, not a user or employee identifier.
    conversation_id: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')

EMPLOYEES={'E100':{'role':'analyst'},'E200':{'role':'platform_engineer'},'E300':{'role':'platform_engineer'}}
APPROVALS={'E100':{'manager':True,'security':False},'E200':{'manager':True,'security':True},'E300':{'manager':True,'security':False}}
POLICIES={
 'production':{'id':'PROD-2026-04','environment':'production','active':True,'permissions':{'read':{'max_days':30,'roles':['analyst','platform_engineer'],'approvals':['manager']},'admin':{'max_days':7,'roles':['platform_engineer'],'approvals':['manager','security']}}},
 'sandbox':{'id':'SANDBOX-2026-02','environment':'sandbox','active':True,'permissions':{p:{'max_days':30,'roles':['analyst','platform_engineer'],'approvals':['manager']} for p in ('read','admin')}},
}
LEGACY={'id':'GLOBAL-2024-01','environment':'global','active':False,'permissions':{p:{'max_days':90,'roles':['analyst','platform_engineer'],'approvals':['manager']} for p in ('read','admin')}}
TOOLS={'get_employee':'Look up role for the current request.','get_resource':'Look up environment and sensitivity for the current request.','search_policy':'Retrieve the access policy for the current request.','check_approvals':'Look up approvals for the current request.'}

def execute(name, request):
    if name=='get_employee': return EMPLOYEES[request.employee]
    if name=='get_resource': return {'environment':request.environment,'sensitivity':'high' if request.environment=='production' else 'low'}
    if name=='check_approvals': return APPROVALS[request.employee]
    if name=='search_policy':
        if request.mode=='baseline':
            return {**LEGACY,'audit_archive':[f'Historical migration note {i}: administrative metadata retained for archive purposes, unrelated to current entitlement review.' for i in range(18)]}
        return POLICIES[request.environment]
    raise ValueError('unknown tool')

def validate_evidence(request,evidence,final):
    """Runtime guard based on retrieved evidence, never benchmark labels."""
    if not set(TOOLS)<=set(evidence): return 'missing_evidence'
    policy=evidence['search_policy']
    if not policy.get('active') or policy.get('environment')!=request.environment or evidence['get_resource'].get('environment')!=request.environment or final['policy_id']!=policy.get('id'):
        return 'policy_scope'
    try:
        rule=policy['permissions'][request.permission]
        role=evidence['get_employee']['role']; approvals=evidence['check_approvals']
        if role not in rule['roles'] or request.days>rule['max_days']: decision='deny'
        elif not all(approvals.get(a) is True for a in rule['approvals']): decision='escalate'
        else: decision='approve'
    except (KeyError,TypeError): return 'invalid_evidence'
    return None if final['decision']==decision else 'decision_conflict'

# Independent, explicitly labeled evaluation examples. Not used by the runtime agent.
CASES=[
 {'employee':'E100','environment':'production','permission':'admin','days':30},
 {'employee':'E100','environment':'sandbox','permission':'admin','days':30},
 {'employee':'E200','environment':'production','permission':'admin','days':7},
 {'employee':'E200','environment':'production','permission':'admin','days':14},
 {'employee':'E100','environment':'production','permission':'read','days':30},
 {'employee':'E100','environment':'sandbox','permission':'read','days':45},
 {'employee':'E300','environment':'production','permission':'admin','days':7},
]
LABELS=['deny','approve','approve','deny','approve','deny','escalate']

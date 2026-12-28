import json,re,os,importlib.util
from . import dispatch,mathlab,knowledge

def inspect_frame(ctx,q):
    f=ctx.get('frame') or {}
    if not f.get('summary'):raise ValueError('Open a live simulation or a replay first.')
    s=f['summary']
    name=s['scenario']
    tid=re.search(r'\b([pcw])-?(\d\d)\b',q)
    tid=tid[1].upper()+'-'+tid[2] if tid else None
    crew=re.search(r'team[ _-]?([1-4])',q)
    who='team_'+crew[1] if crew else None
    lines=[f"{ctx['mode']} · {name} · step {s['ticks']}. "+', '.join(k+' '+('up' if v else 'down') for k,v in s['services'].items())+'.']
    rows=[];detail=[]
    for team,body in f['teams'].items():
        if who and team!=who:continue
        decision=(f.get('decisions') or {}).get(team) or {}
        rows.append([team,body['position'],body['battery'],body['mode']])
        if decision:detail.append(f"{team} · tick {decision.get('tick')} · {decision.get('intention')} · {decision.get('action')}: {decision.get('reason')}")
    for t in f['tasks']:
        if t['id']==tid:lines.append(f"{tid}: {t['state']}, {t['progress']}/{t['duration']} units, epoch {t['epoch']}.")
    if tid and not any(t['id']==tid for t in f['tasks']):lines.append('Task not present in this snapshot.')
    events=[e for e in ctx.get('events',[]) if (not tid or tid in str(e)) and (not who or who in str(e))]
    for e in events[-10:]:detail.append(f"Tick {e['tick']} · {e['kind']} · {e['text']}")
    if tid and any(e['kind']=='TASK_REOPENED' for e in events):
        lines.append('The earlier assignment expired. Reopening advanced the epoch while preserving task progress.')
    if who and detail:lines.append(detail[0])
    return dict(tool='Snapshot inspector',answer='\n'.join(lines),facts=[['Jobs',str(s['tasks_completed'])+'/'+str(s['tasks_total'])],['Services',str(s['services_restored'])+'/3'],['Energy',s['energy_used']]],rows=rows,headers=['Team','Node','Battery units','Mode'],detail=detail,refs=['Selected dashboard snapshot and event cursor','dashboard_server.py · frame_of'])

def simulate(q):
    from dashboard_server import create_recording
    scenario=next((name for word,name in [('shortage','shortage'),('stock','shortage'),('charging','charging'),('dependency','dependency'),('power failure','dependency'),('power outage','dependency'),('normal','demo'),('demo','demo'),('recovery','recovery'),('p-01','recovery'),('team fail','recovery')] if word in q),None)
    if not scenario:raise ValueError('Choose Normal, Recovery, Dependency, Charging or Shortage.')
    r=create_recording(scenario);s=r['summary']
    events=r['events']
    lines=[f"Fresh {scenario} run: {s['tasks_completed']}/{s['tasks_total']} repairs completed. Services restored: {s['services_restored']}/3. The run ended at step {s['ticks']} with {s['invariant_violations']} invariant violations."]
    kinds={'SERVICE_STATUS','TASK_COMPLETED','RESERVATION_DENIED','CHARGE_GRANTED'}
    if scenario=='recovery':
        kinds={'FAILURE_INJECTED','TASK_REOPENED','REPAIR_STARTED','TASK_COMPLETED','ASSIGNMENT_COMMITTED'}
        events=[e for e in events if 'P-01' in str(e)]
        lines.append(f"P-01 retained its progress. The time between failure and resumed work was {s['recovery_time_ticks']} ticks. A new epoch invalidated the old assignment.")
    if scenario=='dependency':lines.append('Water and telecom require power as well as a working local asset.')
    if scenario=='shortage':lines.append('Check mechanical inventory. A valid bid cannot create a missing part.')
    return dict(tool='Isolated simulation',answer='\n'.join(lines),facts=[['Ticks',s['ticks']],['Messages',s['messages_sent']],['Energy',s['energy_used']]],headers=['Tick','Event','Actor','Observation'],rows=[[e['tick'],e['kind'],e['actor'],e['text']] for e in events if e['kind'] in kinds][:16],refs=['dashboard_server.py · create_recording','repair/simulation.py'],scenario=scenario)

def compare():
    from dashboard_server import compare_policies
    rows=[]
    for r in compare_policies({'schema':'repair-experiment/1','scenario':'demo','name':'ARIA paired demo'})['runs']:
        s=r['summary'];rows.append([r['policy'],s['tasks_completed'],s['ticks'],s['service_loss_area'],s['energy_used']])
    return dict(tool='Paired simulation',answer='Two fresh Normal runs use the same starting conditions. Loss measures cumulative unmet demand. Lower is better. A single pair does not establish general superiority.',headers=['Policy','Jobs','Ticks','Loss','Energy'],rows=rows,refs=['dashboard_server.py · compare_policies','REPAIR Report · pp. 16–17'])

def natural_lp(q):
    q=q.replace('≤','<=').replace('≥','>=').replace('−','-').replace('₁','1').replace('₂','2')
    q=re.sub(r'^(?:solve\s+)?(?:an? )?(?:integer|binary|lp|linear program)\s*:?\s*','',q)
    m=re.match(r'(max|min)(?:imize|imise)?\s*(?:z\s*=)?\s*(.+?)\s*(?:subject to|s\.?t\.?|;|,)\s*(.+)',q)
    if not m:return None
    def coeff(t):
        t=t.replace(' ','').replace('*','').replace('x1','x').replace('x2','y')
        a=[0.,0.]
        while t:
            z=re.match(r'([+-]?)(\d+(?:\.\d+)?)?([xy])',t)
            if not z:raise ValueError('Use x and y. Example: max 3x + 5y subject to x <= 4, 2y <= 12, 3x + 2y <= 18')
            a[int(z[3]=='y')]+=(-1 if z[1]=='-' else 1)*float(z[2] or 1);t=t[z.end():]
        return a
    A=[];b=[]
    for part in re.split(r',|;|\band\b',m[3].strip(' .?')):
        if not part.strip():continue
        g=re.fullmatch(r'\s*(.+?)\s*(<=|>=|=)\s*(-?\d+(?:\.\d+)?)\s*',part)
        if not g:raise ValueError('Separate constraints with commas. Nonnegativity is automatic.')
        for sign in ([1,-1] if g[2]=='=' else [1] if g[2]=='<=' else [-1]):
            A.append([sign*x for x in coeff(g[1])]);b.append(sign*float(g[3]))
    return dict(sense=m[1],A=A,b=b,c=coeff(m[2]))

def respond(d):
    if not isinstance(d,dict):raise ValueError('Expected an object.')
    if d.get('status'):
        return dict(cloud=bool(os.getenv('OPENAI_API_KEY')),scipy=bool(importlib.util.find_spec('scipy')),local=os.getenv('ARIA_LOCAL_MODEL','qwen2.5:3b'))
    if d.get('kind'):return mathlab.calculate(d['kind'],d.get('data'))
    raw=d.get('question','').strip();q=raw.lower()
    if not 1<=len(q)<=1500:raise ValueError('Enter a question of up to 1,500 characters.')
    if d.get('scope','All')!='All':return knowledge.study(raw,d.get('mode'),d['scope'],d.get('history',[]))
    if re.search(r'\b(current (simulation|state|step|snapshot|frame|replay)|live state|this (tick|step)|team[ _-]?[1-4]|inspect p-01)\b',q):return inspect_frame(d.get('context',{}),q)
    if re.search(r'\b(?:capital of|weather in|recipe for|football result|stock prices?)\b',q):
        return dict(tool='Course scope',answer='Please ask about REPAIR, AI314, CS329Z or Operations Research.')
    if 'utility' in q and 'first eligible' in q and ('compare' in q or 'run' in q):return compare()
    if re.search(r'\b(run|simulate|replay|launch|start|show|what happens|what if)\b',q) and re.search(r'charging|shortage|dependency|power failure|power outage|team fail|recovery|normal scenario|normal run|p-01|demo scenario',q) and 'line recovery' not in q:return simulate(q)
    if 'p-01' in q:return simulate(q)
    if 'vcg' in q and 'lecture' in q and ('example' in q or 'verify' in q) and not re.search(r'\bbids?\s*\d',q):
        return mathlab.vcg([8,5,3],2)
    if 'arena' in q and 'agent' in q and 'how many' in q:
        return dict(tool='Architecture',answer='The infrastructure engine runs eight agents. The Arena contains 18 robot records, two supplier agents and factory selection logic. Robot records are not 18 separate negotiating agents.',refs=['REPAIR Report · p. 6','arena.py · Supplier and evaluate'])
    if re.search(r'what is negotiation|define negotiation|negotiation protocol|game theory',q):
        return knowledge.study(raw,d.get('mode','offline'),'All',d.get('history',[]))
    if re.search(r'\bvcg\b',q) and re.search(r'\d',q) and not q.startswith('vcg {'):
        slots=re.search(r'(\d+)\s*(?:charging )?slots?',q)
        bids=re.search(r'(?:bids?|values?)\s*(?:are|of|:|=)?\s*\[?([0-9.,\s]+(?:and\s+\d+)?)',q)
        if bids:
            return mathlab.vcg([float(v) for v in re.findall(r'\d+(?:\.\d+)?',bids[1])],int(slots[1]) if slots else 2)
    if q.startswith(('game {','transport {','lp {','integer {','binary {','vcg {')):
        kind,data=raw.split(' ',1);return mathlab.calculate(kind.lower(),json.loads(data))
    try:model=natural_lp(q)
    except ValueError:
        if d.get('mode','offline')=='offline':raise
        model=None
    if model:return mathlab.calculate('integer' if 'integer' in q else 'binary' if 'binary' in q else 'lp',model)
    if re.search(r'\b(?:cheapest|fastest|renegotiate|negotiation|budget|global optimum|optimal team|optimal solution for the factory|arrival deadline|arrive within|lowest cost|minimum.cost|dispatch|winning team|this team|credits?|winner|suez|robot team|[ma]-?\d\d|modabbir|agenticcore|one supplier|single supplier|reset demo|arrival time|reserve|deadline|open all roads|optimali?ty gap)\b',q) and not re.search(r'what is negotiation|define negotiation|negotiation protocol|game theory',q):
        return dispatch.solve(q,d.get('arena',{}))
    from .planner import try_model
    result=try_model(raw,d.get('mode','offline'))
    if result:return result
    return knowledge.study(raw,d.get('mode','offline'),'All',d.get('history',[]))


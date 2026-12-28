"""Independent binary search over the same priced, eligible robot data as the Arena."""
import re
from collections import Counter
from copy import deepcopy
import arena

def verify(r,objective):
    o=r['options']
    stock={(c['id'],p):n for c in r['world']['companies'] for p,n in c['parts'].items()}
    need=Counter(r['roles'])
    candidates=[(a,a['floor'] if r['rounds']==2 else a['list_price'])
                for a in r['world']['fleet'] if a['eligible']]
    best=None
    nodes=pruned=0
    def visit(i,team,cost,t):
        nonlocal best,nodes,pruned
        nodes+=1
        left=o['count']-len(team)
        score=(cost,t) if objective=='cost' else (t,cost)
        if cost>o['budget'] or len(candidates)-i<left or (best and score>best[:2]):
            pruned+=1
            return
        if not left:
            key=(*score,tuple(x['id'] for x in team))
            if best is None or key<best: best=key
            return
        a,fee=candidates[i]
        k=(a['company'],a['part'])
        if need[a['skill']] and (not a['part'] or stock[k]) and (o['split'] or not team or team[0]['company']==a['company']):
            need[a['skill']]-=1
            if a['part']: stock[k]-=1
            visit(i+1,team+[a],cost+fee,max(t,a['eta']))
            if a['part']: stock[k]+=1
            need[a['skill']]+=1
        visit(i+1,team,cost,t)
    visit(0,[],0,0)
    return best,nodes,pruned

def parse(q,base):
    v=deepcopy(base)
    if re.search(r'\b(defaults?|reset demo|original settings)\b',q):v={}
    for key,patterns in {
        'budget':[r'budget(?:\s+(?:is|to|of|at))?\s*[:=]?\s*(\d+)\b',r'(\d+)\s*credits?\b'],
        'count':[r'(\d+)\s+robots?\b'],
        'deadline':[r'(\d+)\s*(?:min(?:ute)?s?)\b',r'deadline(?: of| to)?\s*[:=]?\s*(\d+)'],
        'reserve':[r'(\d+)\s*%\s*(?:battery reserve|reserve|remaining|battery after|battery on return)',r'(?:reserve|at least)\s*[:=]?\s*(\d+)\s*%']
    }.items():
        for pat in patterns:
            m=re.search(pat,q)
            if m:v[key]=int(m[1]);break
    if 'budget' in q and (m:=re.search(r'(reduce|cut|decrease|decreases|increase|increases|raise).*?by\s+(\d+)%',q)):
        v['budget']=round(base.get('budget',280)*(1+int(m[2])*(1 if m[1] in ('increase','increases','raise') else -1)/100))
    if 'single supplier' in q or 'one supplier' in q:v['split']=False
    if 'allow split' in q:v['split']=True
    if re.search('fastest|quicker|prioriti[sz]e speed|minimum time',q):v['objective']='time'
    if re.search('cheapest|lowest cost|minimum.cost|minimi[sz]e cost',q):v['objective']='cost'
    if 'equipment installation' in q:v['task']='equipment-fit'
    if 'quality inspection' in q:v['task']='quality-audit'
    if 'line recovery' in q:v['task']='line-recovery'
    if 'suez' in q and re.search(r'clos|block',q):v['closed']=sorted(set(v.get('closed',[])+['suez:cairo']))
    if 'open all roads' in q:v['closed']=[]
    m=re.search(r'\b([ma])-?(\d{1,2})\b',q)
    robot=m[1].upper()+'-'+m[2].zfill(2) if m else None
    if 'winner' in q and re.search('loses|fails|battery drops',q):
        prev=arena.evaluate(v)['winner']
        if prev:robot=prev['robots'][0]['id']
    if robot and re.search('loses|fails|battery (?:drops|to|is|=)|set .*battery|unavailable',q):
        pct=re.search(r'(\d+)\s*%',q)
        v.setdefault('robots',{}).setdefault(robot,{}).update({'state':'Busy'} if 'unavailable' in q else {'battery':int(pct[1]) if pct else 0})
    return v,robot

def solve(q,base):
    v,robot=parse(q,base)
    r=arena.evaluate(v)
    o=r['options'];w=r['winner']
    answer=[];facts=[];table=[];proof=[]
    changed=(arena.DEFAULTS | v)!=(arena.DEFAULTS | base)
    if changed:
        prev=arena.evaluate(base)['winner']
        answer.append('Previous request: '+(f"{prev['cost']} credits, {prev['eta']} min." if prev else 'no feasible team.'))
    if robot:
        a=next((a for a in r['world']['fleet'] if a['id']==robot),None)
        if not a:raise ValueError('Unknown robot ID. Try M-01 through M-10 or A-01 through A-08.')
        status=', '.join(a['reasons']) or ('selected' if w and any(i['id']==robot for i in w['robots']) else 'eligible, but outside the winning team')
        answer.append(f"{robot} ({a['skill']}): {status}. Initial battery {a['battery']}%. "+(f"Estimated return {a['remaining']}% vs {o['reserve']}% required." if a['remaining'] is not None else 'No route available.'))
    if r['rounds']==2:
        answer.append(f"No full team fit the {o['budget']}-credit budget at list prices. Round 2 reduced each robot's price by 12 credits under the fixed counteroffer rule.")
    if w:
        ids=' + '.join(a['id'] for a in w['robots'])
        answer.append(f"{ids} wins on {'cost, then arrival' if o['objective']=='cost' else 'arrival, then cost'} at {w['cost']} credits. The last robot arrives after {w['eta']} min. Budget left: {o['budget']-w['cost']} credits.")
        facts=[['Cost',w['cost']],['Full team',str(w['eta'])+' min'],['Round',r['rounds']]]
        for a in w['robots']:
            path=r['routes'][a['company']]
            proof.append(f"{a['id']} · {a['skill']} · {a['price']} credits · {a['remaining']}% after return · "+' → '.join(path['nodes'])+f" ({path['minutes']} min)")
    else:
        answer.append(r['reason'])
        if r['offers']:answer.append(f"Minimum quoted cost: {min(a['cost'] for a in r['offers'])} credits.")
        else:
            counts=Counter(a['skill'] for a in r['world']['fleet'] if a['eligible'])
            answer.append('Eligible / required: '+', '.join(f'{k} {counts[k]}/{n}' for k,n in Counter(r['roles']).items())+'. Check shared parts and supplier restrictions as well.')
        facts=[['Status','Infeasible'],['Budget',o['budget']],['Round',r['rounds']]]
    answer.append(f"{r['feasible']} of {r['combinations']} complete combinations fit the budget in this round.")
    results={}
    for obj,label in [('cost','Lowest cost'),('time','Fastest arrival')]:
        best,n,p=verify(r,obj)
        proof.append(f"{label}: {n} binary search nodes, {p} branches pruned.")
        if best:
            cost,t=best[:2] if obj=='cost' else best[1::-1]
            results[obj]=(cost,t)
            table.append([label,' + '.join(best[2]),cost,t])
        if obj==o['objective']:
            if not w and not best:answer.append('Binary search confirms infeasibility under these constraints.')
            elif best and w:
                x=w['cost' if obj=='cost' else 'eta']
                gap=100*(x-best[0])/max(best[0],1)
                answer.append(f"Optimality gap: {gap:.2f}% on the selected objective. "+('Both objective values match the exact binary optimum.' if results[obj]==(w['cost'],w['eta']) else 'The rankings disagree. Review the inputs.'))
            else:answer.append('Verification mismatch. Do not claim optimality.')
    if len(results)==2:
        a,b=results['cost'];c,d=results['time']
        answer.append(f"Fastest arrival saves {b-d} min for {c-a} additional credits." if b>d else 'Both objectives give the same cost and arrival time.')
    proof+=['xᵢ ∈ {0,1} selects robot i. Minimize Σ priceᵢ xᵢ or the latest selected ETA. Break ties with the other metric, then robot IDs.',
            f"Σ xᵢ = {o['count']}, budget ≤ {o['budget']}, deadline ≤ {o['deadline']} min, reserve ≥ {o['reserve']}%. Supplier split: {o['split']}.",
            'Match exact role counts: '+', '.join(r['roles'])+'. Respect each supplier’s stock per part. Exclude unavailable or unreachable robots.',
            'Scope: current round and task only. The verifier shares route, eligibility and price data, but branches directly on individual robots without using the Arena bundle ranking.']
    return dict(answer='\n'.join(answer),facts=facts,headers=['Objective','Team','Credits','Min'],rows=table,detail=proof,inputs=v,tool='Binary branch and bound',refs=['arena.py · exact_offers / evaluate','aria/dispatch.py · verify','OR 6 · slides 8–11','AI314 L3 · slide 35'])


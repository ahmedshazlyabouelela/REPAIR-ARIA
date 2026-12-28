"""Bounded numerical tools. All inputs are data, never Python expressions."""
import json, math, re
from itertools import product
from repair.market import clear_bids

def numbers(v):
    if not isinstance(v,list) or not 1<=len(v)<=50 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e7 for x in v):
        raise ValueError('Use a nonempty array of up to 50 finite numbers.')
    return v

def matrix(a,m,n):
    if not isinstance(a,list) or len(a)!=m or any(len(numbers(r))!=n for r in a):raise ValueError(f'Expected a {m} by {n} matrix.')
    return a

def game(data):
    A=matrix(data['A'],2,2);B=matrix(data['B'],2,2)
    states=list(product(range(2),repeat=2))
    val=lambda i,j:(A[i][j],B[i][j])
    pure=[(i,j) for i,j in states if A[i][j]>=A[1-i][j] and B[i][j]>=B[i][1-j]]
    label=lambda p:f'R{p[0]+1}/C{p[1]+1}'
    welfare={p:sum(val(*p)) for p in states}
    frontier=[p for p in states if not any(all(x>=y for x,y in zip(val(*o),val(*p))) and welfare[o]>welfare[p] for o in states)]
    details=['A is the row player, B the column player. Each maximizes its own payoff.','A pure equilibrium survives both unilateral deviations. Pareto comparisons here use pure outcomes only.']
    answer=['Pure Nash: '+(', '.join(map(label,pure)) or 'none')+'.','Pareto efficient: '+', '.join(map(label,frontier))+'.']
    def prob(M):
        den=M[0][0]-M[0][1]-M[1][0]+M[1][1]
        return (M[1][1]-M[0][1])/den if den else None
    q=prob(A);p=prob(list(zip(*B)))
    if q is not None and p is not None and 0<p<1 and 0<q<1:
        answer.append(f"Interior mixed Nash: P(R1) = {p:.4g}, P(C1) = {q:.4g}.")
        details.append('Each player randomizes to make the other indifferent between actions.')
    else:details.append('No unique interior mix identified. Continuums of mixed equilibria in degenerate games are not enumerated.')
    if pure and min(welfare.values())>=0 and min(welfare[x] for x in pure)>0:
        answer.append(f"Pure price of anarchy = {max(welfare.values())} / {min(welfare[x] for x in pure)} = {max(welfare.values())/min(welfare[x] for x in pure):.4g}.")
    return dict(tool='2 × 2 game',answer='\n'.join(answer),headers=['Outcome','A','B','Welfare','Nash'],rows=[[label(x),*val(*x),welfare[x],'Yes' if x in pure else 'No'] for x in states],detail=details,refs=['AI314 L4 · slides 8–12, 40','aria/mathlab.py · game'])

def vcg(v,k):
    numbers(v)
    if not 1<=len(v)<=4:raise ValueError('Use one to four bids.')
    r=clear_bids([{'team':f'team_{i+1}','bid':x} for i,x in enumerate(v)],k,'vcg')
    rows=[[a['team'],a['bid'],'Yes' if a['won'] else 'No',a['payment'],round(a['bid']-a['payment'],4) if a['won'] else 0] for a in r['rows']]
    return dict(tool='VCG market',answer=f"Winners: {', '.join(r['winners']) or 'none'}. Reported welfare is {r['reported_welfare']:g}. Total payment is {r['total_payment']:g} virtual points.",
        headers=['Team','Bid','Wins','Pays','Utility*'],rows=rows,detail=['Each winner pays the welfare others lose because it participated. With identical slots and unit demand this equals the highest losing bid, or zero if there is no losing bid.','* Utility assumes truthful bids. This is a single charging round, not a guarantee of minimum city outage.'],refs=['AI314 L4 · slides 28–29, 44','repair/market.py · clear_bids'])

def result(name,z,x,detail,refs):
    return dict(tool=name,answer=f'Optimal objective = {z:.6g}.',headers=['Variable','Value'],rows=[[f'x{i+1}',round(float(t),6)] for i,t in enumerate(x)],detail=detail,refs=refs)

def optimize(data,kind):
    c=numbers(data['c']);b=numbers(data['b']);A=matrix(data['A'],len(b),len(c))
    sense=data.get('sense','max')
    if sense not in ('min','max'):raise ValueError('Choose min or max.')
    sign=1 if sense=='min' else -1
    detail=[f'{sense} c·x subject to A·x ≤ b, x ≥ 0. Domain: {kind}.','c = '+str(c)]+[f'{row} · x ≤ {rhs}' for row,rhs in zip(A,b)]
    refs=['OR 2 · slides 6–16','OR 6 · slides 5–11']
    if kind=='binary' and len(c)<=16 and len(b)<=12:
        best=None
        for x in product([0,1],repeat=len(c)):
            if all(sum(a*y for a,y in zip(row,x))<=rhs+1e-9 for row,rhs in zip(A,b)):
                t=sign*sum(a*y for a,y in zip(c,x))
                if best is None or t<best[0]:best=(t,x)
        if best is None:return dict(tool='Binary enumeration',answer='Infeasible. No binary vector satisfies every constraint.',detail=detail)
        return result('Binary enumeration',sign*best[0],best[1],detail+[f'Checked {2**len(c)} binary assignments.'],refs)
    # The common bounded, two-variable teaching case needs no optional packages.
    if len(c)==2 and all(x>=0 for row in A for x in row) and all(x>=0 for x in b) and all(any(row[j]>0 for row in A) for j in (0,1)):
        from fractions import Fraction
        from itertools import combinations
        lines=[tuple(Fraction(str(x)) for x in [*row,rhs]) for row,rhs in zip(A,b)]
        upper=[min(z/row[j] for row in lines if row[j] for z in [row[2]]) for j in (0,1)]
        vertices=set()
        for (a,h,u),(d,e,v) in combinations(lines+[(1,0,0),(0,1,0)],2):
            det=a*e-h*d
            if not det:continue
            x,y=Fraction(u*e-h*v,det),Fraction(a*v-u*d,det)
            if x>=0 and y>=0 and all(i*x+j*y<=k for i,j,k in lines):vertices.add((x,y))
        cx,cy=[Fraction(str(v)) for v in c]
        score=lambda xy:sign*(cx*xy[0]+cy*xy[1])
        sol=min(sorted(vertices),key=score)
        detail.append('LP vertices: '+', '.join(f'({x}, {y})' for x,y in sorted(vertices)))
        detail.append(f'LP bound = {float(sign*score(sol)):.6g}.')
        if kind=='integer' and min(upper)<=10000 and len(lines)<=20:
            j=int(upper[1]<upper[0])
            def points():
                for a in range(math.floor(upper[j])+1):
                    k=min((row[2]-row[j]*a)/row[1-j] for row in lines if row[1-j])
                    other=math.floor(k) if sign*c[1-j]<0 else 0
                    yield (other,a) if j else (a,other)
            sol=min(points(),key=score)
            detail.append('For each integer value on the shorter axis, compare the best feasible endpoint on the other axis.')
        if kind=='lp' or (kind=='integer' and min(upper)<=10000 and len(lines)<=20):
            point=list(map(float,sol))
            out=result('Exact integer search' if kind=='integer' else 'Graphical LP',float(sign*score(sol)),point,detail,refs)
            if all(x>0 for x in b):out['plot']=dict(A=A,b=b,x=point)
            return out
    import numpy as np
    from scipy.optimize import milp,Bounds,LinearConstraint
    sol=milp(sign*np.array(c),integrality=0 if kind=='lp' else 1,bounds=Bounds(0,1 if kind=='binary' else np.inf),constraints=LinearConstraint(A,-np.inf,b),options={'time_limit':5.0,'mip_rel_gap':0.0})
    if not sol.success:return dict(tool='HiGHS',answer=sol.message,detail=detail)
    detail.append('Constraint slack: '+str((np.array(b)-np.array(A)@sol.x).round(6).tolist()))
    if kind!='lp':
        rel=milp(sign*np.array(c),bounds=Bounds(0,1 if kind=='binary' else np.inf),constraints=LinearConstraint(A,-np.inf,b))
        if rel.success:detail.append(f'LP relaxation bound = {sign*rel.fun:.6g}.')
    out=result('HiGHS · '+kind,sign*sol.fun,sol.x,detail,refs)
    if len(c)==2 and all(t>0 for t in c) and all(t>=0 for row in A for t in row) and all(t>0 for t in b) and all(any(row[i]>0 for row in A) for i in range(2)):
        out['plot']=dict(A=A,b=b,x=sol.x.tolist())
    return out

def transport(d):
    s=numbers(d['supply']);t=numbers(d['demand']);m=len(s);n=len(t)
    C=matrix(d['cost'],m,n)
    if min(s+t)<0 or abs(sum(s)-sum(t))>1e-7:raise ValueError('Use nonnegative balanced supply and demand. Add a dummy source or destination if needed.')
    cap=matrix(d.get('cap',[[sum(s)]*n for _ in s]),m,n)
    if any(min(row)<0 for row in cap):raise ValueError('Capacities cannot be negative. Use zero for a prohibited lane.')
    # Successive shortest paths with reverse residual arcs. Bellman-Ford accepts negative costs.
    N=m+n+2;src=N-2;sink=N-1;edges=[]
    def add(u,v,lim,c):
        edges.extend([[u,v,lim,c],[v,u,0,-c]])
    for i in range(m):
        for j in range(n):add(i,m+j,cap[i][j],C[i][j])
    for i,x in enumerate(s):add(src,i,x,0)
    for j,x in enumerate(t):add(m+j,sink,x,0)
    left=sum(s);steps=[]
    while left>1e-8:
        dist=[math.inf]*N;dist[src]=0;prev=[None]*N
        for _ in range(N-1):
            changed=False
            for k,(u,v,r,c) in enumerate(edges):
                if r>1e-9 and dist[u]+c<dist[v]-1e-9:
                    prev[v]=k;dist[v]=dist[u]+c;changed=True
            if not changed:break
        if prev[sink] is None:return dict(tool='Transport',answer='Infeasible: admissible lanes cannot satisfy all demand.',detail=steps)
        v=sink;path=[]
        while v!=src:
            if len(path)>=N:raise ValueError('Numerical cycle. Try integer costs.')
            k=prev[v];path.append(k);v=edges[k][0]
        qty=min(edges[k][2] for k in path)
        for k in path:edges[k][2]-=qty;edges[k^1][2]+=qty
        left-=qty;steps.append(f'Augment {qty:g} units at marginal cost {dist[sink]:g}.')
        if len(steps)>600:raise ValueError('Iteration limit. Use a smaller matrix.')
    rows=[[edges[2*(i*n+j)+1][2] for j in range(n)] for i in range(m)]
    z=sum(C[i][j]*rows[i][j] for i in range(m) for j in range(n))
    return dict(tool='Minimum-cost flow',answer=f'Optimal shipping cost = {z:g}. All supply and demand constraints hold.',headers=['Source']+[f'D{j+1}' for j in range(n)],rows=[[f'S{i+1}',*x] for i,x in enumerate(rows)],detail=['Residual arcs allow earlier shipments to be rerouted. Zero capacity prohibits a lane.']+steps,refs=['OR 3 · slides 3–8','OR 5 · slides 5–15','aria/mathlab.py · transport'])

def calculate(kind,d):
    if not isinstance(d,dict):raise ValueError('Expected a JSON object.')
    if kind=='vcg':return vcg(d['bids'],d['slots'])
    if kind=='game':return game(d)
    if kind=='transport':
        if len(d['supply'])>12 or len(d['demand'])>12:raise ValueError('Use at most 12 sources and 12 destinations.')
        return transport(d)
    if kind in ('lp','integer','binary'):return optimize(d,kind)
    raise ValueError('Unknown calculation.')


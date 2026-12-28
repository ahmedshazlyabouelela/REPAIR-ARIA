"""Optional language-to-model proposal. Only typed math inputs pass to the solver."""
import json,re
from .knowledge import provider
from .mathlab import calculate

def try_model(q,mode):
    if mode not in ('cloud','local','hybrid') or not re.search(r'\b(solve|calculate|compute|formulate|maximize|minimize|optimise|optimize|find)\b',q,re.I):return
    if not re.search(r'\d',q) or not re.search(r'\b(lp|integer|binary|linear|payoffs?|profit|supply|demand|shipping|transportation|nash|game|vcg|units|hours|objective|constraints?)\b',q,re.I):return
    prompt="""Translate this OR or game problem into one JSON object with keys kind and data.
No Markdown. Do not solve it. Return {} if missing values or unsupported conditions. Never invent data.
lp, integer or binary: data={"sense":"min" or "max","c":[...],"A":[[...]],"b":[...]}. Variables nonnegative. Each row is <=. Negate >= rows. Expand equalities to two inequalities.
game: data={"A":[[a,b],[c,d]], "B":[[e,f],[g,h]]} for two players and two strategies each.
vcg: data={"bids":[...],"slots":k} for identical slots and unit demand.
transport: data={"supply":[...],"demand":[...],"cost":[[...]],"cap":[[...]]}. Omit cap if unconstrained."""
    engine,s=provider(mode,q,[],[],'',system=prompt)
    if not engine:return
    try:
        obj=json.loads(s.strip().strip(chr(96)).removeprefix('json'))
        kind,d=obj['kind'],obj['data']
        out=calculate(kind,d)
    except (ValueError,TypeError,IndexError,KeyError,ArithmeticError,AttributeError,RecursionError):return
    out['notice']='Model proposed by '+engine+'. Check its coefficients under Method and checks. The solver verifies only this formulation.'
    out['detail']=['Proposed '+kind+' model: '+json.dumps(d)]+out.get('detail',[])
    return out

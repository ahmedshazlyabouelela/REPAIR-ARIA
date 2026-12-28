"""Reproducible paired experiments. No readings, scores, or winners are pre-filled."""
from __future__ import annotations

import math
import statistics
import threading
import uuid
from collections import Counter
from dataclasses import replace

from experiments import (ExperimentSimulation, POLICIES as DISPATCH, integer, parse_experiment,
                         require_fields)
from repair.market import POLICIES as CHARGING, allocate
from repair.models import SERVICES, TEAM_IDS

# A Pareto comparison requires explicit directions. Equal vectors do not dominate.
OBJECTIVES={'tasks_completed':1,'services_restored':1,'service_loss':-1,'energy':-1,
            'wait_team_ticks':-1,'work_fairness':1}
METRICS=tuple(OBJECTIVES)+('ticks','messages','rejected_proposals','refusals','expired_assignments',
                            'duplicate_deliveries','violations','charging_welfare','grants',
                            'mean_granted_wait','unserved_at_end')

def stats(values):
    vals=[v for v in values if v is not None]
    if not vals: return {'mean':None,'sd':None,'n':0}
    return {'mean':statistics.fmean(vals),'sd':statistics.stdev(vals) if len(vals)>1 else None,'n':len(vals)}


def one_run(exp, *, preset_disabled=False):
    sim=ExperimentSimulation(exp)
    sim.capture_decisions=False
    if preset_disabled: sim.use_preset_failure=False
    first={s:0 if v else None for s,v in sim.service_state().items()}
    latest=dict(first)
    wait=Counter()
    while sim.tick < sim.config.max_ticks:
        if sim.all_complete() and all(sim.service_state().values()) and sim.settled() and not sim.has_pending_scenario_events():
            break
        # A queue interval [t,t+1) is measured after depot allocation at t.
        sim.step()
        for team in sim.agents['depot'].charge_queue:
            wait[team]+=1
        for s,up in sim.service_state().items():
            if not up: latest[s]=None
            elif latest[s] is None: latest[s]=sim.tick
            if first[s] is None and up: first[s]=sim.tick
    summary=sim.summary()
    completed=Counter(e['actor'] for e in sim.events if e['kind']=='TASK_COMPLETED')
    work=[sim.repair_work[t] for t in TEAM_IDS]
    depot=sim.agents['depot']
    waits=[n for values in depot.waits.values() for n in values]
    messages=Counter(m['kind'] for m in sim.bus.log)
    row=dict(seed=exp.config.seed,ticks=sim.tick,tasks_completed=summary['tasks_completed'],
             tasks_total=summary['tasks_total'],services_restored=summary['services_restored'],
             service_loss=summary['service_loss_area'],energy=summary['energy_used'],
             wait_team_ticks=sum(wait.values()),grants=len(waits),
             mean_granted_wait=statistics.fmean(waits) if waits else None,
             unserved_at_end=len(depot.charge_queue),
             # No work: no evidence of a fair distribution. Preserve missingness.
             work_fairness=sum(work)**2/(len(work)*sum(x*x for x in work)) if any(work) else None,
             messages=sim.bus.sent,rejected_proposals=messages['REJECT_PROPOSAL'],refusals=messages['REFUSE'],
             expired_assignments=messages['TIMEOUT_NOTICE'],
             duplicate_deliveries=sum(max(0,len(m['deliveries'])-1) for m in sim.bus.log),
             violations=summary['invariant_violations'],charging_welfare=sum(sim.charging_outcome(r)['welfare'] for r in depot.rounds),
             teams={t:{'completed':completed[t],'work':sim.repair_work[t],'wait':wait[t]} for t in TEAM_IDS},
             first_service_tick=first,final_return_tick=latest,
             charging_rounds=len(depot.rounds),unserved=list(depot.charge_queue))
    return row


def fixed_failures(exp):
    """Freeze the original Recovery trigger to the same team/tick/duration for all policies."""
    if exp.scenario!='recovery' or any(e['kind']=='team_failure' for e in exp.events):
        return exp,False,None
    reference=ExperimentSimulation(replace(exp,policy='utility',charging_policy='fifo'))
    reference.capture_decisions=False
    for _ in range(exp.config.max_ticks):
        reference.step()
        if reference.failure_tick is not None:
            ev=dict(kind='team_failure',tick=reference.failure_tick,team_id=reference.failed_team,
                    duration=reference.return_tick-reference.failure_tick)
            # A return outside the horizon is allowed by the solver; the observation is censored.
            return replace(exp,events=(*exp.events,ev)),True,ev
        if reference.all_complete() and reference.settled() and not reference.has_pending_scenario_events(): break
    return exp,True,None


def dominant(left,right):
    # If *all* policies have no work we exclude that criterion in evaluate().
    diffs=[(left[k]-right[k])*direction for k,direction in OBJECTIVES.items()
           if k in left and k in right and left[k] is not None and right[k] is not None]
    if not diffs: return False
    return all(d>=-1e-10 for d in diffs) and any(d>1e-10 for d in diffs)


def validate_batch(raw):
    raw=require_fields(raw,('experiment','seeds'),'paired evaluation')
    exp=parse_experiment(raw.get('experiment',{'scenario':'charging'}))
    if exp.manual_thermal:
        raise ValueError('Use scheduled temperature/reset events for reproducible comparisons.')
    n=integer(raw.get('seeds',20),1,30,'seeds')
    if exp.config.seed+n-1>2147483647: raise ValueError('Seed range exceeds maximum')
    return exp,n


def evaluate(exp,count,progress=lambda done,total:None):
    groups={f'{d}/{c}':[] for d in DISPATCH for c in CHARGING}
    schedules=[]
    keys=list(groups)
    total=len(keys)*count
    for i in range(count):
        seed=exp.config.seed+i
        spec=replace(exp,config=replace(exp.config,seed=seed))
        spec,disable,failure=fixed_failures(spec)
        schedules.append({'seed':seed,'events':list(spec.events),'preset_recovery_frozen':disable})
        for j,k in enumerate(keys):
            d,c=k.split('/')
            groups[k].append(one_run(replace(spec,policy=d,charging_policy=c),preset_disabled=disable))
            progress(i*len(keys)+j+1,total)
    results=[]
    for key,rows in groups.items():
        aggregated={m:stats(r[m] for r in rows) for m in METRICS}
        services={s:{name:stats(r[name][s] for r in rows) for name in ('first_service_tick','final_return_tick')} for s in SERVICES}
        teams={t:{m:stats(r['teams'][t][m] for r in rows) for m in ('completed','work','wait')} for t in TEAM_IDS}
        results.append(dict(policy=key,metrics=aggregated,services=services,teams=teams,runs=rows))
    usable=[m for m in OBJECTIVES if all(r['metrics'][m]['n']==count for r in results)]
    vectors={r['policy']:{m:r['metrics'][m]['mean'] for m in usable} for r in results}
    for r in results:
        v=vectors[r['policy']]
        r['dominated_by']=[k for k,w in vectors.items() if dominant(w,v)]
        r['pareto']=not r['dominated_by']
    return dict(experiment=exp.export(),seed_count=count,run_count=total,
                seeds=[s['seed'] for s in schedules],schedules=schedules,
                objectives={m:OBJECTIVES[m] for m in usable},policies=results,
                dispersion='sample standard deviation; null if n < 2')


class BatchWorker:
    """Only one CPU-bound study at a time, independent of all live simulation state."""
    def __init__(self):
        self.lock=threading.Lock()
        self.current=None

    def start(self,raw):
        exp,count=validate_batch(raw)
        with self.lock:
            if self.current and self.current['state']=='running':
                raise ValueError('A comparison is already running')
            job=dict(id=uuid.uuid4().hex,state='running',done=0,total=count*len(CHARGING)*len(DISPATCH))
            self.current=job
        def progress(n,_):
            with self.lock: job['done']=n
        def work():
            try:
                result=evaluate(exp,count,progress)
                with self.lock: job.update(state='complete',result=result)
            except Exception as exc:
                with self.lock: job.update(state='error',error=str(exc))
        threading.Thread(target=work,daemon=True,name='repair-policy-study').start()
        return {'id':job['id'],'total':job['total']}

    def get(self,uid):
        with self.lock:
            if not self.current or self.current['id']!=uid: return None
            return dict(self.current)


def market_lab(raw):
    raw=require_fields(raw,('entries','slots'),'charging lab')
    slots=integer(raw.get('slots',2),1,4,'slots')
    entries=raw.get('entries')
    if not isinstance(entries,list) or not entries: raise ValueError('Add at least one participating team')
    actual=[allocate(entries,slots,p) for p in CHARGING]
    truth=[dict(e,bid=e['value']) for e in entries]
    return {'actual':actual,'truthful':[allocate(truth,slots,p) for p in CHARGING]}


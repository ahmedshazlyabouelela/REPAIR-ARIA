"""Deliberation for repair crews. Inputs are local observations or received mail."""
from __future__ import annotations

PLANS = {
    'IDLE': ('listen','evaluate bids'),
    'AWAITING_RESOURCES': ('reserve spare','commit','collect if needed','travel','repair','return'),
    'AWAITING_START': ('wait for start','collect if needed','travel','repair','return'),
    'TO_DEPOT': ('reach depot','collect spare','travel','repair','return'),
    'TO_TASK': ('travel to task','repair','return'),
    'REPAIRING': ('repair','return'),
    'RETURNING': ('return to depot','return carried parts'),
    'WAITING_CHARGE': ('wait for slot','charge','release slot'),
    'CHARGING': ('charge','release slot'),
}
REASONS={
    'PICKUP':'The reservation is valid and the team has reached the depot.',
    'REPAIR':'The team is at the assigned site with a committed job.',
    'CHARGE':'The depot granted a charging slot and the battery is not full.',
    'RETURN_PARTS':'Unused parts must return to depot inventory.',
    'TO_DEPOT':'The assigned repair needs a reserved spare from the depot.',
    'TO_TASK':'The authorized repair site is the next waypoint.',
    'RETURNING':'Return to the depot after releasing or completing a commitment.',
    'WAITING_CHARGE':'A charging request is pending; a grant is required.',
    'AWAITING_START':'The spare is reserved; wait for the operator to commit the task.',
    'AWAITING_RESOURCES':'The team accepted the task and requested its spare.',
    'IDLE':'No feasible new commitment selected in this step.',
}


def idle_choice(candidates, need_charge, body, config):
    """Order feasible intentions. The returned branch drives action, not just display."""
    if need_charge and body['battery'] < config.energy_capacity:
        return 'charge', None
    if candidates:
        return 'bid', min(candidates, key=lambda x:(-x[0], x[1]))
    return 'listen', None


def commitment_energy(ctx, body, task, mode, token):
    """Remaining work + shortest authorized route + return energy + safety margin."""
    node=body['transit_target'] or body['position']
    road=body['transit_remaining'] if body['transit_target'] else 0
    collect=not task['part_consumed'] and token not in body['carried'] and mode not in ('TO_TASK','REPAIRING')
    if collect:
        road+=ctx.route(node,'D')[0]; node='D'
    road+=ctx.route(node,task['node'])[0] + ctx.route(task['node'],'D')[0]
    return road*ctx.config.move_energy+(task['duration']-task['progress'])*ctx.config.repair_energy+ctx.config.safety_margin


def observe(team, ctx, body):
    if not body['enabled'] and team.last_observation is not None:
        # An offline crew does not receive a fresh lease or global task progress.
        return {**team.last_observation,'enabled':False,'stale':True}
    own=body['assignment']
    current=team.current
    if current:
        last=body['last_result']
        if (last.get('kind')=='REPAIR' and last.get('ok') and
            (last.get('task_id'),last.get('epoch'))==(current['id'],current['epoch'])):
            current['progress']=last.get('progress',current['progress'])
            current['part_consumed']=True
    offers=[{'task':p['task_id'],'priority':p['task']['priority']} for p in team.catalog.values()
            if p['close_tick']>ctx.tick and p['task']['skill'] in team.skills]
    return dict(as_of=ctx.tick,stale=not body['enabled'],position=body['position'],battery=body['battery'],enabled=body['enabled'],
                skills=list(team.skills),assignment=own['task_id'] if own else None,
                epoch=own['epoch'] if own else None,lease_until=own['deadline'] if own else None,
                progress=current['progress'] if current else None,offers=offers)


def finish(team, ctx, before, old_mode, old_task):
    notes=ctx.notes
    outbound=ctx.outbound
    current=team.current
    mode=team.mode
    if not before['enabled']:
        intent,action,reason,plan='suspend','NO_ACTION','Team offline; actions and heartbeats are suspended.',('wait for recovery','recheck lease')
    else:
        intent=('repair '+current['id'] if current else
                'obtain charge' if mode in ('CHARGING','WAITING_CHARGE') else
                'return to depot' if mode=='RETURNING' else 'monitor offers')
        plan=PLANS.get(mode,())
        action=ctx.physical[0] if ctx.physical else (outbound[-1]['kind'] if outbound else 'WAIT')
        if action=='HEARTBEAT' and mode in ('AWAITING_START','AWAITING_RESOURCES'):
            reason=REASONS[mode]
        elif action=='BID':
            bid=next(x for x in reversed(outbound) if x['kind']=='BID')
            intent='bid for '+bid['task']; plan=('submit best feasible bid','await award')
            reason='Highest utility among feasible unexpired offers.'
        elif action=='REFUSE':
            reason=outbound[-1].get('reason') or 'Local feasibility check failed.'
        elif action=='REJECT':
            reason=outbound[-1].get('reason') or 'Cannot keep the proposed commitment.'
        elif action=='CHARGE_REQUEST':
            reason='Battery reserve would be insufficient for work, or is below the charging threshold.'
        elif action=='MOVE':
            reason=REASONS.get(mode,'Follow the shortest feasible public route.')
        else:
            reason=REASONS.get(action) or (notes[-1][1] if notes else REASONS.get(mode,'Continue the current plan.'))
        if action=='MOVE' and mode=='IDLE':
            intent='obtain charge';plan=('return to depot','request a slot');reason='Reach the depot before requesting charge.'
    causes=[text for kind,text in notes if kind in ('LOCAL_ABORT','TEAM_OFFLINE','TEAM_ONLINE','AWARD_ACCEPTED','CHARGE_STARTED','BDI_REVIEW')]
    if old_task and not current and not causes: causes.append('Previous commitment finished; choose the next intention.')
    if mode!=old_mode and not causes: causes.append(f'Plan advanced: {old_mode} → {mode}')
    goals=['maintain energy reserve']
    if current: goals.insert(0,'complete '+current['id'])
    elif before['offers']: goals.insert(0,'restore a feasible high-value service')
    if mode in ('CHARGING','WAITING_CHARGE') or before['battery']<25: goals.append('obtain a charging slot')
    return dict(tick=ctx.tick,beliefs=before,desires=goals,intention=intent,plan=list(plan),
                action=action,parameters=ctx.physical[1] if ctx.physical else {},
                reason=reason,reconsideration=causes,mail=outbound)


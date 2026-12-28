"""Two independent districts, each running the existing eight real Python agents.
Local IDs are namespaced in the observer view. No cross-district resource sharing
or dispatch is implied. Recordings never connect to USB or mutate the live run.
"""
import copy
from repair.scenarios import build_simulation
from repair.models import Config, OPERATORS


def build_challenge(values):
    if not isinstance(values, dict) or set(values) - {'scenario', 'seed'}:
        raise ValueError('Expected scenario and seed only')
    scenario = values.get('scenario', 'recovery')
    seed = values.get('seed', 7)
    if scenario not in ('demo', 'recovery', 'charging', 'shortage'):
        raise ValueError('Unknown challenge scenario')
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2147483646:
        raise ValueError('Seed must be an integer from 0 to 2147483646')
    worlds = [build_simulation(scenario, Config(seed=seed+i, max_message_delay=2,
                  max_ticks=240), quiet=True) for i in range(2)]
    # Different road timings make the districts visually and experimentally distinct.
    for a,b in [('D','A'),('A','P1'),('B','P2')]:
        worlds[1].roads.graph[a][b] += 1
        worlds[1].roads.graph[b][a] += 1
    frames, events, question = [], [], None
    previous = [0,0]
    def frame():
        districts=[]
        for i,sim in enumerate(worlds):
            snap=sim.snapshot(include_logs=False)
            snap['decisions']={k:copy.deepcopy(getattr(v,'decision',None)) for k,v in sim.agents.items()}
            districts.append(snap)
        return {'tick':max(s.tick for s in worlds),'districts':districts}
    frames.append(frame())
    for _ in range(240):
        for i,sim in enumerate(worlds):
            if sim.all_complete() and sim.settled() and not sim.has_pending_scenario_events(): continue
            # Capture the operator's actual information immediately before the decision.
            rounds=copy.deepcopy(sim.agents[OPERATORS['power']].auctions)
            sim.step()
            for event in sim.events[previous[i]:]:
                events.append({**event,'district':i})
                if question is None and event['kind']=='AWARD_SELECTED' and event['data']['task_id']=='P-01':
                    bids=rounds.get('P-01',{}).get('bids',{})
                    question={'district':i,'task':'P-01','pause_index':len(frames)-1,
                              'reveal_index':len(frames),'winner':event['data']['team_id'],
                              'tick':event['tick'],'bids':bids,
                              'reason':'Utility descending, then estimated ticks ascending, then team ID; assignment authority also checks availability.'}
            previous[i]=len(sim.events)
        frames.append(frame())
        if all(s.all_complete() and s.settled() and not s.has_pending_scenario_events() for s in worlds):break
    if not question: raise ValueError('No award generated for challenge')
    registry=[{'id':f'{zone}:{agent.id}','district':i,'local_id':agent.id,
               'kind':'team' if agent.id.startswith('team_') else 'depot' if agent.id=='depot' else 'operator'}
              for i,sim in enumerate(worlds) for zone in [f'zone_{i+1}'] for agent in sim.agents.values()]
    roads=[[(a,b,c) for a,edges in sim.roads.graph.items() for b,c in edges.items() if a<b] for sim in worlds]
    return {'schema':'repair-challenge/1','scenario':scenario,'seed':seed,'agent_count':len(registry),
            'agents':registry,'district_count':2,'facility_count':12,'depot_count':2,
            'scope':'Two independent districts; local auctions, inventory and charging. No cross-district dispatch. USB is isolated.',
            'frames':frames,'events':events,'roads':roads,'question':question}

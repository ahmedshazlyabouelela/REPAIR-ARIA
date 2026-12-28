"""Independent, deterministic robot procurement and dispatch simulation."""
from __future__ import annotations

import heapq
import json
from itertools import combinations, product
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / 'dist' / 'arena' / 'config.json'
SKILLS = ('Electrical', 'Mechanical', 'Inspection')
STATES = ('Available', 'Busy', 'Charging')
TASKS = {
    'line-recovery': {'name': 'Production line recovery', 'roles': list(SKILLS),
                      'parts': {'Electrical': 'module', 'Mechanical': 'bearing'},
                      'minutes': 30, 'energy': 12},
    'equipment-fit': {'name': 'Equipment installation', 'roles': ['Mechanical'],
                      'parts': {'Mechanical': 'bearing'}, 'minutes': 45, 'energy': 16},
    'quality-audit': {'name': 'Quality inspection', 'roles': ['Inspection'],
                      'parts': {}, 'minutes': 20, 'energy': 8},
}
DEFAULTS = {'task': 'line-recovery', 'count': 3, 'deadline': 165, 'budget': 280,
            'reserve': 15, 'objective': 'cost', 'split': True}


def configuration():
    return json.loads(CONFIG_FILE.read_text(encoding='utf-8'))


def context(config):
    nodes = config['nodes']
    roads = [{'id': a + ':' + b, 'from': a, 'to': b, 'km': km, 'minutes': minutes,
              'points': [nodes[a][:2], *points, nodes[b][:2]]}
             for a, b, km, minutes, points in config['roads']]
    fleet = []
    companies = []
    for company in config['companies']:
        companies.append({k: v for k, v in company.items() if k not in ('robots', 'prefix')})
        for i, (skill, battery, state, base, efficiency) in enumerate(company['robots'], 1):
            fleet.append({'id': f"{company['prefix']}-{i:02d}", 'company': company['id'],
                          'node': company['node'], 'skill': skill, 'battery': battery,
                          'state': state, 'base': base, 'energy_factor': efficiency})
    return {'map_image': config['map_image'], 'map_size': config['map_size'],
            'factory': config['factory'], 'nodes': nodes, 'roads': roads,
            'companies': companies, 'fleet': fleet, 'tasks': TASKS, 'defaults': DEFAULTS}


def integer(value, lower, upper, label):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f'{label} must be a whole number from {lower} to {upper}.')
    return value


def dispatch_inputs(values, world):
    if not isinstance(values, dict) or set(values) - {*DEFAULTS, 'closed', 'robots', 'parts'}:
        raise ValueError('Unknown request field or invalid request object.')
    options = DEFAULTS | values
    if options['task'] not in list(TASKS) or options['objective'] not in ('cost', 'time'):
        raise ValueError('Unknown task or objective.')
    for key, lo, hi in [('count', 1, 6), ('deadline', 1, 720), ('budget', 1, 10000), ('reserve', 0, 100)]:
        integer(options[key], lo, hi, key)
    if type(options['split']) is not bool:
        raise ValueError('Split must be true or false.')
    closed = options.get('closed', [])
    if not isinstance(closed, list) or any(x not in [r['id'] for r in world['roads']] for x in closed):
        raise ValueError('Choose known roads to close.')
    changes = options.get('robots', {})
    if not isinstance(changes, dict) or set(changes) - {r['id'] for r in world['fleet']}:
        raise ValueError('Choose known robots to edit.')
    for robot in world['fleet']:
        edit = changes.get(robot['id'], {})
        if not isinstance(edit, dict) or set(edit) - {'battery', 'state'}:
            raise ValueError('Robot edits can only change battery and availability.')
        robot['battery'] = integer(edit.get('battery', robot['battery']), 0, 100, 'battery')
        robot['state'] = edit.get('state', robot['state'])
        if robot['state'] not in STATES:
            raise ValueError('Unknown robot state.')
    parts = options.get('parts', {})
    if not isinstance(parts, dict) or set(parts) - {c['id'] for c in world['companies']}:
        raise ValueError('Choose known suppliers to edit.')
    for company in world['companies']:
        edit = parts.get(company['id'], {})
        if not isinstance(edit, dict) or set(edit) - company['parts'].keys():
            raise ValueError('Unknown spare part.')
        company['parts'] = {k: integer(edit.get(k, v), 0, 20, 'stock')
                            for k, v in company['parts'].items()}
    return options, sorted(set(closed))


def route(world, origin, target, closed):
    """Dijkstra with travel minutes as weight; ties use total km then node IDs."""
    graph = {node: [] for node in world['nodes']}
    for edge in world['roads']:
        if edge['id'] not in closed:
            a, b = edge['from'], edge['to']
            graph[a].append((b, edge['minutes'], edge['km'], edge['points']))
            graph[b].append((a, edge['minutes'], edge['km'], edge['points'][::-1]))
    queue = [(0, 0, (origin,), [])]
    visited = set()
    while queue:
        minutes, km, nodes, legs = heapq.heappop(queue)
        current = nodes[-1]
        if current in visited:
            continue
        if current == target:
            return {'minutes': minutes, 'km': km, 'nodes': nodes, 'legs': legs}
        visited.add(current)
        for nxt, duration, distance, points in graph[current]:
            if nxt not in visited:
                leg = {'minutes': duration, 'km': distance, 'points': points}
                heapq.heappush(queue, (minutes + duration, km + distance,
                                       (*nodes, nxt), [*legs, leg]))
    return None


def robot_offers(world, options, closed, roles):
    task = TASKS[options['task']]
    target = world['factory']['node']
    routes = {c['id']: route(world, c['node'], target, closed) for c in world['companies']}
    companies = {c['id']: c for c in world['companies']}
    for robot in world['fleet']:
        path = routes[robot['company']]
        needs = task['parts'].get(robot['skill'])
        reason = []
        if robot['state'] != 'Available':
            reason.append(robot['state'])
        if robot['skill'] not in roles:
            reason.append('Skill not requested')
        if needs and companies[robot['company']]['parts'][needs] == 0:
            reason.append(f'No {needs} in stock')
        move = round(path['km'] * 0.12 * robot['energy_factor'], 2) if path else None
        remaining = round(robot['battery'] - 2 * move - task['energy'], 2) if path else None
        if path is None:
            reason.append('No open route')
        else:
            if path['minutes'] > options['deadline']:
                reason.append('Arrival deadline missed')
            if remaining < options['reserve']:
                reason.append('Insufficient battery after return')
        fee = robot['base'] + round(path['km'] * 0.13) if path else None
        robot.update(part=needs, eta=path['minutes'] if path else None, remaining=remaining,
                     travel_energy=move, eligible=not reason, reasons=reason,
                     list_price=fee, floor=fee - 12 if fee is not None else None)
    return routes


class Supplier:
    """Quotes subsets from its own eligible fleet, subject to shared stock."""
    def __init__(self, company, fleet):
        self.company = company
        self.eligible = [r for r in fleet if r['company'] == company['id'] and r['eligible']]

    def proposals(self, roles, count, concession):
        yield ()
        for size in range(1, min(count, len(self.eligible)) + 1):
            for bundle in combinations(self.eligible, size):
                if any(sum(r['skill'] == skill for r in bundle) > roles.count(skill) for skill in SKILLS):
                    continue
                if any(sum(r['part'] == part for r in bundle) > stock
                       for part, stock in self.company['parts'].items()):
                    continue
                yield tuple(r | {'price': max(r['floor'], r['list_price'] - concession)} for r in bundle)


def exact_offers(suppliers, roles, options, concession):
    count = len(roles)
    best = {}
    total = within = 0
    for pieces in product(*(s.proposals(roles, count, concession) for s in suppliers)):
        key = '/'.join(str(len(p)) for p in pieces)
        if not options['split'] and all(pieces):
            continue
        robots = [r for p in pieces for r in p]
        if len(robots) != count or sorted(r['skill'] for r in robots) != sorted(roles):
            continue
        total += 1
        cost = sum(r['price'] for r in robots)
        eta = max(r['eta'] for r in robots)
        valid = cost <= options['budget']
        within += valid
        primary = (cost, eta) if options['objective'] == 'cost' else (eta, cost)
        rank = (not valid, *primary, tuple(r['id'] for r in robots))
        if key not in best or rank < best[key][0]:
            best[key] = rank, {'mix': key, 'cost': cost, 'eta': eta, 'within_budget': valid,
                               'robots': [{'id': r['id'], 'company': r['company'], 'skill': r['skill'],
                                           'price': r['price'], 'eta': r['eta'], 'part': r['part'],
                                           'remaining': r['remaining']} for r in robots]}
    return [v for _, v in sorted(best.values())], total, within


def evaluate(values):
    world = context(configuration())
    options, closed = dispatch_inputs(values, world)
    task = TASKS[options['task']]
    roles = [task['roles'][i % len(task['roles'])] for i in range(options['count'])]
    routes = robot_offers(world, options, closed, roles)
    suppliers = [Supplier(c, world['fleet']) for c in world['companies']]
    events = []
    def event(round_no, act, sender, receiver, note):
        events.append({'round': round_no, 'act': act, 'sender': sender, 'receiver': receiver, 'note': note})
    factory = world['factory']['name']
    def quote(round_no, supplier, concession):
        bundles = [b for b in supplier.proposals(roles, len(roles), concession) if b]
        bundles = [b for b in bundles if options['split'] or len(b) == len(roles)]
        if not bundles:
            event(round_no, 'REFUSE', supplier.company['name'], factory,
                  'No bundle meets the required roles, size and operational constraints.')
            return
        biggest = max(map(len, bundles))
        sample = min((b for b in bundles if len(b) == biggest),
                     key=lambda b: (sum(r['price'] for r in b), tuple(r['id'] for r in b)))
        cost = sum(r['price'] for r in sample)
        label = ', '.join(r['id'] for r in sample)
        event(round_no, 'PROPOSE', supplier.company['name'], factory,
              f"{len(bundles)} bundle(s). Example: {label} · {cost} credits · "
              f"{max(r['eta'] for r in sample)} min. " +
              ('Counteroffer: 12 credits less per robot.' if concession else 'Initial list prices.'))

    for s in suppliers:
        event(1, 'CFP', factory, s.company['name'],
              f"Request {', '.join(roles)} · deadline {options['deadline']} min · budget {options['budget']} credits.")
    for s in suppliers:
        quote(1, s, 0)
    first, total, within = exact_offers(suppliers, roles, options, 0)
    final, rounds = first, 1
    if total and not within:
        rounds = 2
        for s in suppliers:
            event(2, 'CFP', factory, s.company['name'], 'Counteroffer: submit your lowest permitted prices.')
        for s in suppliers:
            quote(2, s, 12)
        final, total, within = exact_offers(suppliers, roles, options, 12)
    winner = final[0] if within else None
    why = ('Dispatch is feasible under all current constraints.' if winner else
           'Available offers exceed the budget even after negotiation.' if total else
           'No complete team covers the requested roles under the route, battery, stock and deadline constraints.')
    for s in suppliers:
        event(rounds, 'RECOMMENDATION', factory, s.company['name'],
              f"Proposed allocation: {sum(r['company'] == s.company['id'] for r in winner['robots'])} robot(s); awaiting approval."
              if winner else why)
    return dict(world=world, options={k: options[k] for k in DEFAULTS}, closed=closed,
                routes=routes, roles=roles, offers=final, initial_offers=first, winner=winner,
                combinations=total, feasible=within, rounds=rounds, timeline=events, reason=why)

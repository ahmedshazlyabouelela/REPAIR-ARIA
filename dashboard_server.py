"""Local HTTP API, live controller, and verified JSON replay for REPAIR."""
from __future__ import annotations

import argparse
import copy
import json
import math
import mimetypes
import re
import threading
from dataclasses import asdict, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import repair as engine
from experiments import (POLICIES, SCENARIOS, ExperimentSimulation,
                         integer, number, parse_experiment, require_fields)
from hardware_bridge import SerialBridge, UnoBridge
from course_lab import BatchWorker, market_lab
from challenge import build_challenge
import arena


ROOT = Path(__file__).resolve().parent
STATIC = ROOT / 'dist'
RECORDING_SCHEMA = 'repair-dashboard-recording/1'
VERSION = '4.0.0'
MAX_REQUEST = 24 * 1024 * 1024

STATIC_FILES = {
    '/': 'index.html',
    '/index.html': 'index.html',
    '/logo.png': 'logo.png',
    '/app.js': 'app.js',
    '/styles.css': 'styles.css',
    '/favicon.svg': 'favicon.svg',

    '/fonts/NotoSansArabic-Regular.ttf': 'fonts/NotoSansArabic-Regular.ttf',
    '/fonts/NotoSansArabic-Bold.ttf': 'fonts/NotoSansArabic-Bold.ttf',

    '/data/repair_colab_run.json': 'data/repair_colab_run.json'
}

STATIC_FILES.update({'/lab.js':'lab.js','/lab.css':'lab.css','/challenge.js':'challenge.js','/challenge.css':'challenge.css'})
STATIC_FILES.update({f'/{f}':f for f in ('aria.css','aria.js','stanford.html')})
STATIC_FILES.update({'/arena.js': 'arena.js', '/arena.css': 'arena.css'})
STATIC_FILES.update({f'/data/{name}.json': f'data/{name}.json' for name in SCENARIOS})
STATIC_FILES.update({f'/data/{name}.json': f'data/{name}.json'
                     for name in ('thermal_experiment', 'handoff_experiment','charging_pressure','protocol_faults')})

NODES = [
    {'id': 'D', 'x': 97, 'y': 212, 'label': 'المخزن والشحن', 'kind': 'depot'},
    {'id': 'A', 'x': 290, 'y': 212, 'label': 'تقاطع A', 'kind': 'junction'},
    {'id': 'B', 'x': 542, 'y': 212, 'label': 'تقاطع B', 'kind': 'junction'},
    {'id': 'P1', 'x': 290, 'y': 73, 'label': 'كهرباء 01', 'kind': 'asset', 'service': 'power'},
    {'id': 'P2', 'x': 770, 'y': 73, 'label': 'كهرباء 02', 'kind': 'asset', 'service': 'power'},
    {'id': 'W1', 'x': 770, 'y': 337, 'label': 'مياه 01', 'kind': 'asset', 'service': 'water'},
    {'id': 'W2', 'x': 290, 'y': 337, 'label': 'مياه 02', 'kind': 'asset', 'service': 'water'},
    {'id': 'C1', 'x': 770, 'y': 212, 'label': 'اتصالات 01', 'kind': 'asset', 'service': 'telecom'},
    {'id': 'C2', 'x': 493, 'y': 73, 'label': 'اتصالات 02', 'kind': 'asset', 'service': 'telecom'},
]


def topology(sim):
    edges = [{'from': a, 'to': b, 'cost': cost}
             for a, targets in sim.roads.graph.items()
             for b, cost in targets.items() if a < b]
    return {'nodes': copy.deepcopy(NODES), 'edges': edges}


def frame_of(sim):
    if isinstance(sim, engine.Simulation):
        view = sim.snapshot(include_logs=False)
    else:
        view = sim.snapshot()
        view.pop('events')
        view.pop('messages')
    view.pop('reservations')
    view.pop('config')
    view.update(tick=sim.tick, event_cursor=len(sim.events), message_cursor=len(sim.bus.log))
    view['depot'] = {'queue': list(sim.agents['depot'].charge_queue),
                     'charging': list(sim.charge_authority), 'charge_slots': sim.config.charge_slots}
    if hasattr(sim,'capture_decisions'):
        view['warehouse']=dict(sim.warehouse)
        view['decisions']={team:sim.agents[team].decision for team in engine.TEAM_IDS}
        depot=sim.agents['depot']
        view['depot'].update(policy=depot.charge_policy,last_round=sim.charging_outcome(depot.rounds[-1]) if depot.rounds else None)
    if isinstance(sim, ExperimentSimulation):
        view['thermal'] = sim.thermal.state()
    return view


def complete(sim):
    return sim.all_complete() and all(sim.service_state().values())


def finished(sim):
    pending = (sim.has_pending_scenario_events() if isinstance(sim, engine.Simulation)
               else sim.return_tick is not None)
    return sim.tick >= sim.config.max_ticks or (
        complete(sim) and sim.settled() and not pending)


def outcome(sim):
    if isinstance(sim, ExperimentSimulation) and sim.manual_thermal and sim.tick < sim.config.max_ticks:
        return 'ready' if sim.tick == 0 else 'in_progress'
    if not finished(sim):
        return 'ready' if sim.tick == 0 else 'in_progress'
    return 'completed' if complete(sim) else 'incomplete'


def make_config(implementation, values):
    require_fields(values, asdict(implementation.Config()), 'configuration')
    for key, value in values.items():
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError('Configuration must contain finite numbers')
        if key != 'duplicate_rate' and type(value) is not int:
            raise ValueError(key + ' must be an integer')
    config = implementation.Config(**values)
    if config.max_ticks > 2000 or config.energy_capacity > 10000:
        raise ValueError('Maximum 2000 ticks and 10000 battery units for this dashboard')
    return config


class SimulationController:
    def __init__(self, implementation=None, scenario='recovery', *, hardware=True):
        self.engine = implementation or engine
        self.lock = threading.RLock()
        self.bridge = SerialBridge(self.on_sensor_sample,on_health=self.on_sensor_health) if hardware else None
        self.uno = UnoBridge() if hardware else None
        self.port_guard=threading.Lock()
        self.serial_armed = False
        self.output_mode = 'live'
        self.output_revision = -1
        self.run_id = 0
        self.revision = 0
        self.reset({'scenario': scenario})

    def reset(self, options=None):
        options = require_fields(options or {}, ('scenario', 'config', 'experiment'), 'reset')
        if 'experiment' in options:
            if set(options) != {'experiment'}:
                raise ValueError('Send a preset or an experiment')
            experiment = parse_experiment(options['experiment'])
        else:
            experiment = None
        with self.lock:
            if experiment:
                if self.engine.Simulation is not engine.Simulation:
                    raise ValueError('Custom experiments require the current REPAIR engine')
                self.sim = ExperimentSimulation(experiment)
            else:
                scenario = options.get('scenario', 'recovery')
                if scenario not in SCENARIOS:
                    raise ValueError('Unknown scenario')
                config = make_config(self.engine, options.get('config', {}))
                self.sim = self.engine.build_simulation(scenario, config, quiet=True)
            self.experiment = experiment
            self.run_id += 1
            self.revision += 1
            self.map = topology(self.sim)
            self.frames = [frame_of(self.sim)]
            self.actions = []
            self.last_telemetry = None
            self.serial_armed = False
            self.output_mode = 'live'
            self.sync_output()
            return self.state()

    def sync_output(self):
        if self.bridge and self.output_mode == 'live':
            self.bridge.set_output(self.sim.service_state(), getattr(self.sim, 'power_interlock', False))
        if self.uno and self.output_mode=='live':
            w=getattr(self.sim,'warehouse',{})
            token=1+(self.run_id*1000000+w.get('incident',0))%4294967294
            self.uno.set_alert(w.get('active',False),token)

    def state(self, telemetry_only=False):
        with self.lock:
            thermal = self.sim.thermal.state() if self.experiment else None
            if thermal and self.needs_sensor_reset(self.sim.thermal):
                hardware = self.bridge.state() if self.bridge else {}
                thermal['cooled'] = bool(hardware.get('fresh') and
                    hardware['sample']['temp_c'] <= thermal['reset_below_c'])
            state = {'source': 'python-live', 'server_version': VERSION,
                     'outcome': outcome(self.sim), 'frame': self.frames[-1],
                     'thermal': thermal, 'telemetry': self.last_telemetry,
                     'serial_armed': self.serial_armed, 'output_mode': self.output_mode,
                     'can_step': self.sim.tick < self.sim.config.max_ticks and
                         (not finished(self.sim) or self.has_manual_thermal()),
                     'name': self.experiment.name if self.experiment else None,
                     'run_id': self.run_id, 'revision': self.revision}
            if not telemetry_only:
                state.update(config=asdict(self.sim.config), map=self.map,
                             events=self.sim.events, messages=self.sim.bus.log,
                             experiment=self.experiment.export() if self.experiment else None)
            return state

    def step(self, count=1):
        integer(count, 1, 20, 'count')
        with self.lock:
            self.output_mode = 'live'
            for _ in range(count):
                if finished(self.sim) and not (
                    self.has_manual_thermal() and self.sim.tick < self.sim.config.max_ticks
                ):
                    break
                self.sim.step()
                self.frames.append(frame_of(self.sim))
                self.revision += 1
            self.sync_output()
            return self.state()

    def has_manual_thermal(self):
        return bool(self.experiment and self.experiment.manual_thermal)

    def export(self):
        with self.lock:
            result = self.sim.snapshot()
            result['dashboard'] = {'schema': RECORDING_SCHEMA, 'map': copy.deepcopy(self.map),
                                   'frames': copy.deepcopy(self.frames), 'outcome': outcome(self.sim)}
            if self.experiment:
                result['experiment'] = self.experiment.export()
                result['interventions'] = copy.deepcopy(self.actions)
            return result

    def experiment_only(self):
        if not self.experiment:
            raise ValueError('Start a thermal experiment from Hardware first')
        return self.sim.thermal

    def observe(self, temperature, source, humidity=None):
        thermal = self.experiment_only()
        if self.sim.tick >= self.sim.config.max_ticks:
            return
        self.last_telemetry = {'temp_c': temperature, 'humidity_pct': humidity, 'source': source}
        before=len(self.sim.events)
        tripped = self.sim.power_agent.perceive_temperature(temperature, source)
        self.frames[-1]['thermal'] = thermal.state()
        if tripped:
            self.actions.append({'kind': 'temperature', 'tick': self.sim.tick,
                                 **(self.last_telemetry or {'temp_c':thermal.latest_temperature,'source':thermal.source})})
        if len(self.sim.events)!=before:
            self.frames[-1] = frame_of(self.sim)
            self.revision += 1
            self.sync_output()

    def on_sensor_health(self,status):
        if status not in ('stale','sensor_error','disconnected'): return
        with self.lock:
            if self.serial_armed and self.output_mode=='live' and self.experiment:
                t=self.sim.thermal
                t.belief='unknown'
                t.describe('SENSOR_UNAVAILABLE','No fresh SHT31 observation: hold current isolation',
                           'hold', 'esp32', None)
                self.sim.events[-1]['data']['status']=status
                self.frames[-1]=frame_of(self.sim)
                self.revision+=1

    def on_sensor_sample(self, temperature, humidity):
        with self.lock:
            if self.serial_armed and self.output_mode == 'live' and self.experiment:
                self.observe(temperature, 'esp32', humidity)

    def virtual_sample(self, temperature):
        with self.lock:
            if self.output_mode != 'live' or self.serial_armed:
                raise ValueError('Use Live mode with ESP32 control disabled for a virtual sample')
            if self.sim.tick >= self.sim.config.max_ticks:
                raise ValueError('Start a new thermal experiment after reaching the tick cap')
            self.observe(number(temperature, -40, 125, 'temperature'), 'virtual')
            return self.state()

    def arm_serial(self, armed):
        if type(armed) is not bool:
            raise ValueError('enabled must be a boolean')
        with self.lock:
            if armed:
                self.experiment_only()
                if self.bridge is None:
                    raise ValueError('USB serial requires the local platform on the ESP32 laptop')
                serial = self.bridge.state()
                if self.output_mode != 'live' or not serial['fresh'] or self.sim.tick >= self.sim.config.max_ticks:
                    raise ValueError('Select Live and wait for a fresh ESP32 sensor reading')
                self.serial_armed = True
                self.observe(serial['sample']['temp_c'], 'esp32', serial['sample']['humidity_pct'])
            else:
                self.serial_armed = False
            return self.state()

    def reset_thermal(self):
        with self.lock:
            if self.output_mode != 'live':
                raise ValueError('Thermal reset is available in Live mode')
            if self.sim.tick >= self.sim.config.max_ticks:
                raise ValueError('Start a new thermal experiment after reaching the tick cap')
            thermal = self.experiment_only()
            if not self.sim.power_interlock:
                raise ValueError('The thermal interlock is not active')
            hardware = self.bridge.state() if self.bridge else {}
            if self.needs_sensor_reset(thermal):
                if not hardware.get('fresh'):
                    raise ValueError('A fresh ESP32 reading is needed for reset')
                sample = hardware['sample']
                if sample['temp_c'] > thermal.threshold - 3:
                    raise ValueError(f'Cool to {thermal.threshold - 3:g} °C or below before resetting')
                self.sim.power_agent.perceive_temperature(sample['temp_c'], 'esp32')
                self.last_telemetry = {**sample, 'source': 'esp32'}
            self.sim.power_agent.request_reconnection(sensor_fresh=hardware.get('fresh', False))
            self.actions.append({'kind': 'thermal_reset', 'tick': self.sim.tick,
                                 **(self.last_telemetry or {'temp_c':thermal.latest_temperature,'source':thermal.source})})
            self.frames[-1] = frame_of(self.sim)
            self.revision += 1
            self.sync_output()
            return self.state()

    def needs_sensor_reset(self, thermal):
        return self.serial_armed or thermal.trigger_source == 'esp32' or thermal.source == 'esp32'

    def show_output(self, data):
        require_fields(data, ('mode', 'services', 'alarm', 'revision','warehouse'), 'maquette output')
        with self.lock:
            mode = data.get('mode')
            revision = integer(data.get('revision'), 0, 9007199254740991, 'revision')
            if mode == 'live':
                services = None
                alarm = False
            elif mode == 'replay':
                services = data.get('services')
                if services is not None:
                    require_fields(services, engine.SERVICES, 'service states')
                    if set(services) != set(engine.SERVICES) or any(
                        type(value) is not bool for value in services.values()):
                        raise ValueError('Expected boolean status for all services')
                alarm = data.get('alarm', False)
                if type(alarm) is not bool:
                    raise ValueError('Invalid alarm value')
            else:
                raise ValueError('Invalid output mode')
            warehouse=data.get('warehouse',False)
            if type(warehouse) is not bool: raise ValueError('Invalid warehouse indicator')
            if revision >= self.output_revision:
                self.output_revision = revision
                self.output_mode = mode
                if mode == 'live':
                    self.sync_output()
                else:
                    self.serial_armed = False
                    if self.bridge:
                        self.bridge.set_output(services, alarm)
                    if self.uno: self.uno.set_alert(warehouse,1,audible=False)
            return {'mode': self.output_mode}

    def hardware_state(self):
        with self.lock:
            state = self.bridge.state() if self.bridge else {}
            return {**state,'uno':self.uno.state() if self.uno else {},
                    'warehouse':dict(getattr(self.sim,'warehouse',{})), 'serial_available': self.bridge is not None, 'serial_armed': self.serial_armed,
                    'output_mode': self.output_mode}

    def connect_board(self,which,port):
        target,other=(self.bridge,self.uno) if which=='esp32' else (self.uno,self.bridge)
        if target is None: raise ValueError('USB requires the local platform')
        with self.port_guard:
            if other and other.state()['port']==port and port: raise ValueError('Choose a different USB port for each board')
            if which=='esp32':
                with self.lock: self.serial_armed=False
            target.connect(port)
        return self.hardware_state()

    def acknowledge_warehouse(self):
        with self.lock:
            if self.output_mode!='live': raise ValueError('Acknowledge the current live run only')
            w=self.sim.warehouse
            if w['active']:
                w['active']=False
                self.sim.record('WAREHOUSE_ACK','operator','Warehouse alert acknowledged',incident=w['incident'])
                self.frames[-1]=frame_of(self.sim); self.revision+=1
                self.sync_output()
            return self.state()



def create_recording(scenario='recovery', config=None, implementation=None, *, experiment=None):
    controller = SimulationController(implementation, scenario, hardware=False)
    if experiment is not None:
        controller.reset({'experiment': experiment})
    elif config:
        controller.reset({'scenario': scenario, 'config': config})
    while not finished(controller.sim):
        controller.step(20)
    record = controller.export()
    if controller.has_manual_thermal() and complete(controller.sim) and controller.sim.settled():
        record['dashboard']['outcome'] = 'completed'
    return record


def restore_legacy_recording(data, implementation=None):
    if not isinstance(data, dict) or not isinstance(data.get('summary'), dict):
        raise ValueError('Not a REPAIR export')
    if isinstance(data.get('dashboard'), dict) and data['dashboard'].get('schema') == RECORDING_SCHEMA:
        return data
    if any(key in data for key in ('experiment', 'interventions')):
        raise ValueError('This export needs its original recording frames')
    scenario = data['summary'].get('scenario')
    if scenario not in SCENARIOS:
        raise ValueError('Unknown scenario in the JSON file')
    implementation = implementation or engine
    config = make_config(implementation, data.get('config', {}))
    candidate = create_recording(scenario, asdict(config), implementation)
    comparable = json.loads(json.dumps({key: value for key, value in candidate.items() if key != 'dashboard'}))
    actual = {key: data.get(key) for key in comparable}
    if comparable != actual and implementation.Simulation is engine.Simulation and data['summary'].get('version')=='1.0.0':
        from baseline import engine_v1
        return restore_legacy_recording(data,engine_v1)
    if comparable != actual:
        raise ValueError('This file cannot be reproduced exactly with the current engine; show its final state instead')
    return candidate


def end_steps(recording):
    return {key: next((frame['tick'] for frame in recording['dashboard']['frames']
                      if frame['summary']['services'][key]), None)
            for key in engine.SERVICES}


def compare_policies(data):
    experiment = parse_experiment(data)
    rows = []
    for policy in POLICIES:
        record = create_recording(experiment=replace(experiment, policy=policy).export())
        rows.append({'policy': policy, 'summary': record['summary'], 'recording': record,
                     'first_available_steps': end_steps(record)})
    return {'experiment': experiment.export(), 'runs': rows}


class DashboardHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, implementation=None, *, hardware=True):
        self.controller = SimulationController(implementation, hardware=hardware)
        self.study=BatchWorker()
        super().__init__(address, DashboardHandler)

    def server_close(self):
        try:
            if self.controller.uno: self.controller.uno.disconnect()
            if self.controller.bridge:
                self.controller.bridge.disconnect()
        finally:
            super().server_close()


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardHTTPServer

    def log_message(self, *_):
        pass

    def send_bytes(self, payload, content_type, status=200, filename=None, revision=None):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        if revision is not None:
            self.send_header('X-REPAIR-Revision', str(revision))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, value, status=200, filename=None, revision=None):
        self.send_bytes(json.dumps(value, ensure_ascii=False, separators=(',', ':'),
                                   allow_nan=False).encode('utf-8'),
                        'application/json; charset=utf-8', status, filename, revision)

    def send_report(self, record, provenance):
        from reports import WORD_MIME, build_report
        content = build_report(record, provenance)
        suffix = '_FirstEligible' if (record.get('experiment') or {}).get('policy') == 'first_eligible' else ''
        filename = (f"REPAIR_{record['summary']['scenario'].title()}{suffix}"
                    f"_Step{record['summary']['ticks']:03d}_Report.docx")
        self.send_bytes(content, WORD_MIME,
                        filename=filename)

    def do_GET(self):
        path = urlsplit(self.path).path
        controller = self.server.controller
        if path == '/api/health':
            self.send_json({'ok': True, 'dashboard_version': VERSION, 'engine_version': controller.engine.VERSION})
        elif path in ('/api/state', '/api/export', '/api/telemetry', '/api/report'):
            with controller.lock:
                if path == '/api/state':
                    self.send_json(controller.state())
                elif path == '/api/export':
                    data = controller.export()
                    self.send_json(data, filename='repair_dashboard_run.json',
                                   revision=controller.revision)
                elif path == '/api/telemetry':
                    self.send_json({**controller.state(telemetry_only=True), 'hardware': controller.hardware_state()})
                else:
                    record = controller.export()
            if path == '/api/report':
                try:
                    self.send_report(record, 'Live Python simulation')
                except ImportError:
                    self.send_json({'error': 'Install python-docx to generate a Word report'}, 503)
        elif path.startswith('/api/lab/study/'):
            job=self.server.study.get(path.rsplit('/',1)[-1])
            self.send_json(job or {'error':'No such study'},200 if job else 404)
        elif path.startswith('/arena/images/'):
            name = path.removeprefix('/arena/images/')
            root = (STATIC / 'arena' / 'images').resolve()
            candidate = (root / name).resolve() if re.fullmatch(r'[A-Za-z0-9_-]+\.(?:png|jpe?g|webp)', name, re.I) else None
            if candidate is None or candidate.parent != root or not candidate.is_file():
                self.send_json({'error': 'Arena image not found'}, 404)
            else:
                self.send_bytes(candidate.read_bytes(), mimetypes.guess_type(candidate.name)[0])
        elif path == '/api/ports':
            self.send_json(controller.bridge.ports() if controller.bridge else
                           {'installed': False, 'ports': [], 'serial_available': False})
        else:
            relative = STATIC_FILES.get(path)
            if relative is None or not (STATIC / relative).is_file():
                self.send_json({'error': 'File or route not found'}, 404)
                return
            kind = mimetypes.guess_type(relative)[0] or 'application/octet-stream'
            if kind.startswith('text/') or kind == 'application/javascript':
                kind += '; charset=utf-8'
            self.send_bytes((STATIC / relative).read_bytes(), kind)

    def do_POST(self):
        try:
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('Content-Type must be application/json')
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_REQUEST:
                raise ValueError('Invalid request size')
            values = json.loads(self.rfile.read(length), parse_constant=reject_constant)
            path = urlsplit(self.path).path
            controller = self.server.controller
            if path == '/api/aria':
                from aria.service import respond
                if length>512000:raise ValueError('Reduce the request size.')
                origin=self.headers.get('Origin')
                if origin and urlsplit(origin).netloc!=self.headers.get('Host'):
                    raise ValueError('Use the same local dashboard.')
                try:
                    self.send_json(respond(values))
                except ImportError:
                    self.send_json({'error':'This solver needs SciPy. Run SETUP_MATH.bat once, then restart.'},503)
                except (IndexError,ArithmeticError,RecursionError):
                    self.send_json({'error':'Check dimensions and numerical ranges.'},400)
                return
            elif path == '/api/aria-replay':
                if values.get('scenario') not in SCENARIOS:raise ValueError('Unknown preset.')
                self.send_json(create_recording(values['scenario']))
                return
            elif path == '/api/uno/dispatch':
                require_fields(values, ('phase', 'modabbir', 'agenticcore'), 'dispatch indicators')
                if controller.uno:
                    controller.uno.set_dispatch(values['phase'], values['modabbir'], values['agenticcore'])
                result = {'ok': True}
            elif path == '/api/arena':
                result = arena.evaluate(values)
                world=result['world']
                images=STATIC/'arena'/'images'
                world['map_available']=(images/world['map_image']).is_file()
                for c in world['companies']:
                    c['photo_available']=(images/c['image']).is_file()
            elif path == '/api/challenge':
                result = build_challenge(values)
            elif path == '/api/prepare-replay':
                result = restore_legacy_recording(values, controller.engine)
            elif path == '/api/report':
                from reports import validate_report_input
                raw = require_fields(values, ('record', 'provenance'), 'report')
                record, provenance = validate_report_input(raw)
                self.send_report(record, provenance)
                return
            elif path == '/api/compare':
                result = compare_policies(values)
            elif path == '/api/lab/market':
                result=market_lab(values)
            elif path == '/api/lab/study':
                result=self.server.study.start(values)
            elif path in ('/api/hardware/connect','/api/uno/connect'):
                require_fields(values, ('port',), 'serial connection')
                result=controller.connect_board('esp32' if path.startswith('/api/hardware') else 'uno',values.get('port'))
            elif path == '/api/uno/disconnect':
                require_fields(values,(), 'disconnect')
                if controller.uno: controller.uno.disconnect()
                result=controller.hardware_state()
            elif path == '/api/uno/ack':
                require_fields(values,(), 'acknowledgement')
                result=controller.acknowledge_warehouse()
            elif path == '/api/hardware/disconnect':
                require_fields(values, (), 'disconnect')
                with controller.lock:
                    controller.serial_armed = False
                if controller.bridge:
                    controller.bridge.disconnect()
                result = controller.hardware_state()
            elif path == '/api/hardware/arm':
                require_fields(values, ('enabled',), 'sensor control')
                result = controller.arm_serial(values.get('enabled'))
            elif path == '/api/hardware/output':
                result = controller.show_output(values)
            elif path == '/api/thermal/sample':
                require_fields(values, ('temp_c',), 'virtual sample')
                result = controller.virtual_sample(values.get('temp_c'))
            elif path == '/api/thermal/reset':
                require_fields(values, (), 'thermal reset')
                try:
                    result = controller.reset_thermal()
                except ValueError as error:
                    with controller.lock:
                        if controller.experiment and controller.output_mode=='live':
                            controller.sim.record('THERMAL_RESET_BLOCKED','power_op',str(error))
                            controller.frames[-1]=frame_of(controller.sim)
                            controller.revision+=1
                    raise
            elif path in ('/api/reset', '/api/step'):
                with controller.lock:
                    if path == '/api/reset':
                        result = controller.reset(require_fields(values, ('scenario', 'config', 'experiment'), 'reset'))
                    else:
                        require_fields(values, ('count',), 'step')
                        result = controller.step(values.get('count', 1))
                    self.send_json(result)
                return
            else:
                self.send_json({'error': 'Unknown API route'}, 404)
                return
            with controller.lock:
                self.send_json(result)
        except ImportError:
            self.send_json({'error': 'Install the packages in requirements.txt for this feature'}, 503)
        except (ValueError, OverflowError, TypeError, KeyError, AttributeError) as error:
            self.send_json({'error': str(error)}, 400)


def reject_constant(token):
    raise ValueError(f'Invalid JSON number {token}')


def start_dashboard(port=8000, host='127.0.0.1', implementation=None, *, hardware=True):
    server = DashboardHTTPServer((host, port), implementation, hardware=hardware)
    worker = threading.Thread(target=server.serve_forever, name='repair-dashboard-http', daemon=True)
    worker.start()
    return server, worker


def stop_dashboard(server):
    server.shutdown()
    server.server_close()


def main():
    parser = argparse.ArgumentParser(description='Local REPAIR simulation platform')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--host', default='127.0.0.1')
    args = parser.parse_args()
    server = DashboardHTTPServer((args.host, args.port))
    print(f'REPAIR platform ready at http://{args.host}:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()


"""Regression checks for REPAIR experiments, Word reports and the ESP32 path."""
from collections import deque
from io import BytesIO
from pathlib import Path
import json
import threading
import time
import urllib.error
import urllib.request
from zipfile import ZipFile

from dashboard_server import compare_policies, create_recording, start_dashboard, stop_dashboard
from hardware_bridge import parse_line

ROOT = Path(__file__).resolve().parent


def test_experiments():
    thermal = json.loads((ROOT / 'dist/data/thermal_experiment.json').read_text())
    recording = create_recording(experiment=thermal)
    frames = recording['dashboard']['frames']
    assert all(frames[45]['summary']['services'].values())
    assert not any(frames[46]['summary']['services'].values())
    assert all(frames[64]['summary']['services'].values())
    assert recording['summary']['service_loss_area'] == 43 * (100 + 80 + 60)
    assert recording['summary']['invariant_violations'] == 0
    assert [event['kind'] for event in recording['events'] if event['kind'].startswith('THERMAL_')] == [
        'THERMAL_TRIPPED', 'THERMAL_RESET']

    handoff = json.loads((ROOT / 'dist/data/handoff_experiment.json').read_text())
    a, b = compare_policies(handoff)['runs']
    assert a['policy'] == 'utility' and b['policy'] == 'first_eligible'
    assert a['summary']['recovery_time_ticks'] == 28
    for run in (a, b):
        assert run['summary']['invariant_violations'] == 0
        assert run['summary']['tasks_total'] == 6
        assert run['recording']['experiment']['policy'] == run['policy']

    custom = create_recording(experiment={'scenario': 'shortage',
        'tasks': [{'id': 'W-02', 'duration': 6}], 'stock': {
            'electrical': 1, 'mechanical': 1, 'telecom': 0}})
    assert custom['summary']['tasks_completed'] == 1
    assert custom['tasks'][0]['duration'] == 6

    bad_experiments = (
        {'tasks': [{'id': 'W-02'}, {'id': 'W-02'}]},
        {'config': {'max_ticks': True}},
        {'events': [{'kind': 'temperature', 'tick': 0, 'temp_c': float('nan')}]},
        {'events': [{'kind': 'team_failure', 'tick': 20, 'team_id': 'team_1', 'duration': 7},
                    {'kind': 'team_failure', 'tick': 22, 'team_id': 'team_1', 'duration': 5}]},
    )
    for invalid in bad_experiments:
        try:
            create_recording(experiment=invalid)
        except ValueError:
            continue
        raise AssertionError(f'Invalid experiment accepted: {invalid}')
    print('Scripted facilities, configurable tasks, paired dispatch policies and invalid JSON checks passed.')


class MockSerial:
    """A byte-stream stand-in for ESP32; preserves split lines and echoes host states."""

    def __init__(self):
        self.input = deque()
        self.output = []
        self.lock = threading.Lock()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def send(self, *chunks):
        with self.lock:
            self.input.extend(chunks)

    def read_until(self, size):
        with self.lock:
            if self.input:
                return self.input.popleft()
        time.sleep(0.01)
        return b''

    def write(self, data):
        self.output.append(data)
        return len(data)


def wait_for(condition, seconds=4):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if condition():
            return
        time.sleep(.02)
    raise AssertionError('Timed out waiting for the serial bridge')


def report_paths(record):
    from docx import Document
    document = Document(BytesIO(record))
    paragraphs = [p.text for p in document.paragraphs]
    tables = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    return '\n'.join(paragraphs + tables)


def test_http_and_hardware():
    server, worker = start_dashboard(port=0)
    controller = server.controller
    device = MockSerial()
    controller.bridge.serial_factory = lambda *a, **k: device
    base = f'http://127.0.0.1:{server.server_port}/'
    no_value = object()

    def request(route, payload=no_value, binary=False, status=200):
        data = None if payload is no_value else json.dumps(payload).encode('utf-8')
        call = urllib.request.Request(base + route, data=data,
            headers={'Content-Type': 'application/json'} if data is not None else {})
        try:
            response = urllib.request.urlopen(call, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            assert response.status == status, (route, response.status, response.read()[:500])
            data = response.read()
            return (data, response.headers) if binary else json.loads(data)

    try:
        setup = {'schema': 'repair-experiment/1', 'name': 'Hardware integration',
                 'scenario': 'dependency', 'tasks': [], 'manual_thermal': True}
        initial = request('api/reset', {'experiment': setup})
        assert initial['frame']['summary']['services_restored'] == 3
        assert initial['outcome'] == 'ready'
        assert request('api/step', {'count': 2})['frame']['tick'] == 2
        request('api/hardware/connect', {'port': 'mock'})
        device.send(b'REPAIR/1,READY\n', b'REPAIR/1,T,2', b'9.00,44.20\n')
        wait_for(lambda: controller.bridge.state()['fresh'])
        wait_for(lambda: b'REPAIR/1,STATE,1,1,1,0\n' in device.output)
        request('api/hardware/arm', {'enabled': True})
        device.send(b'junk', b'REPAIR/1,T,55,20\n', b'x' * 100 + b'\n', b'REPAIR/1,T,45.00,44.20\n')
        wait_for(lambda: controller.state()['thermal']['active'])
        wait_for(lambda: b'REPAIR/1,STATE,0,0,0,1\n' in device.output)
        heated = request('api/telemetry')
        assert heated['frame']['tick'] == 2
        assert heated['frame']['summary']['services_restored'] == 0
        request('api/thermal/reset', {}, status=400)
        request('api/step', {'count': 5})
        device.send(b'REPAIR/1,T,34.00,45.00\n', b'REPAIR/1,SENSOR_ERROR\n')
        wait_for(lambda: controller.bridge.state()['sensor_error'])
        request('api/thermal/reset', {}, status=400)
        device.send(b'REPAIR/1,T,34.00,45.00\n')
        wait_for(lambda: controller.bridge.state()['fresh'] and controller.state()['thermal']['cooled'])
        assert request('api/thermal/reset', {})['frame']['summary']['services_restored'] == 3
        wait_for(lambda: device.output[-1] == b'REPAIR/1,STATE,1,1,1,0\n')
        result = request('api/export')
        assert result['summary']['service_loss_area'] == 1200
        assert result['interventions'][0]['source'] == 'esp32'
        assert result['interventions'][1]['temp_c'] == 34

        replay = {'mode': 'replay', 'services': {'power': True, 'water': False, 'telecom': False},
                  'alarm': False, 'revision': 10}
        request('api/hardware/output', replay)
        wait_for(lambda: device.output[-1] == b'REPAIR/1,STATE,1,0,0,0\n')
        device.send(b'REPAIR/1,T,75,20\n')
        wait_for(lambda: controller.bridge.state()['sample']['temp_c'] == 75)
        assert not controller.state()['thermal']['active']
        request('api/hardware/output', {'mode': 'live', 'revision': 11})
        request('api/hardware/output', replay)
        assert controller.hardware_state()['output_mode'] == 'live'
        request('api/hardware/disconnect', {})
        assert not controller.hardware_state()['connected']
        assert device.output[-1] == b'REPAIR/1,UNKNOWN\n'

        doc, headers = request('api/report', binary=True)
        assert 'Step007' in headers['Content-Disposition']
        assert 'word/document.xml' in ZipFile(BytesIO(doc)).namelist()
        assert 'Thermal Interventions' in report_paths(doc)
        assert 'Thermal Tripped' in report_paths(doc)
        shortage = create_recording('shortage')
        doc2, headers = request('api/report', {'record': shortage, 'provenance': 'replay'}, binary=True)
        assert 'Shortage' in headers['Content-Disposition']
        assert 'Resource Denied' in report_paths(doc2)
        assert 'Thermal Interventions' not in report_paths(doc2)
        assert doc != doc2
        legacy = json.loads((ROOT / 'dist/data/repair_colab_run.json').read_text())
        legacy_report, _ = request('api/report', {'record': legacy, 'provenance': 'snapshot'}, binary=True)
        assert 'Final Service State' in report_paths(legacy_report)
        assert '18,980' in report_paths(legacy_report)
        assert len(request('api/prepare-replay', legacy)['dashboard']['frames']) == 118
        request('api/report', {'record': {}, 'provenance': 'replay'}, status=400)
        assert parse_line(b'REPAIR/1,T,nan,44') is None
        assert parse_line(b'REPAIR/1,T,48,1000') is None
    finally:
        stop_dashboard(server)
        worker.join(timeout=4)
    print('HTTP, Word downloads, legacy import, ESP32 protocol, cooling and replay checks passed.')


if __name__ == '__main__':
    test_experiments()
    test_http_and_hardware()


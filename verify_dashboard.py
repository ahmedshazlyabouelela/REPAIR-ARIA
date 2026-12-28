"""Integration checks for the real engine, HTTP bridge, and recording format."""
import json
import urllib.error
import urllib.request
from pathlib import Path

import repair_agents_part1 as engine
from dashboard_server import SCENARIOS, create_recording, restore_legacy_recording, start_dashboard, stop_dashboard


def request(base, route, payload=None):
    if payload is None:
        req = urllib.request.Request(base + route)
    else:
        req = urllib.request.Request(base + route, json.dumps(payload).encode('utf-8'), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read())


def main():
    assert engine.main(['--self-test']) == 0
    root = Path(__file__).resolve().parent
    original = json.loads((root / 'dist/data/repair_colab_run.json').read_text(encoding='utf-8'))
    reconstructed = restore_legacy_recording(original)
    assert reconstructed['summary'] == original['summary']
    assert reconstructed['dashboard']['frames'][21]['teams']['team_1']['enabled']
    assert not reconstructed['dashboard']['frames'][22]['teams']['team_1']['enabled']
    assert reconstructed['dashboard']['frames'][51]['teams']['team_1']['enabled']
    print('Legacy Colab JSON reproduced exactly; recovery frames verified.')
    for scenario in SCENARIOS:
        recording = create_recording(scenario)
        reference = engine.build_simulation(scenario, quiet=True)
        assert recording['summary'] == reference.run(), scenario
        frames = recording['dashboard']['frames']
        assert [f['tick'] for f in frames] == list(range(recording['summary']['ticks'] + 1))
        for frame in frames:
            assert frame['summary']['invariant_violations'] == 0
            assert frame['event_cursor'] <= len(recording['events'])
            assert frame['message_cursor'] <= len(recording['messages'])
            assert frame['summary']['tasks_completed'] == sum(t['state'] == 'COMPLETED' for t in frame['tasks'])
        print(f"{scenario}: exact final summary and {len(frames)} tick frames verified.")

    server, worker = start_dashboard(port=0)
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        assert request(base, '/api/health')['ok']
        assert request(base, '/api/state')['frame']['tick'] == 0
        assert request(base, '/api/step', {'count': 1})['frame']['tick'] == 1
        for bad in [{'count': 0}, {'count': 21}, {'count': True}, {'count': '3'}]:
            try:
                request(base, '/api/step', bad)
                raise AssertionError('Invalid step accepted')
            except urllib.error.HTTPError as error:
                assert error.code == 400
        assert request(base, '/api/state')['frame']['tick'] == 1
        try:
            request(base, '/api/reset', {'scenario': 'not-a-scenario'})
            raise AssertionError('Invalid scenario accepted')
        except urllib.error.HTTPError as error:
            assert error.code == 400
        assert request(base, '/api/state')['frame']['tick'] == 1
        request(base, '/api/reset', {'scenario': 'recovery'})
        while True:
            response = request(base, '/api/step', {'count': 20})
            if response['outcome'] == 'completed':
                break
            assert response['frame']['tick'] < 240
        exported = request(base, '/api/export')
        # ACL adds REFUSE/REJECT envelopes, so the transport counters and engine version differ.
        for key in ('tasks_completed','services_restored','ticks','energy_used','service_loss_area',
                    'recovery_time_ticks','invariant_violations','consumed_parts'):
            assert exported['summary'][key] == original['summary'][key], key
        assert exported['summary']['messages_sent'] > original['summary']['messages_sent']
        assert request(base, '/api/step', {'count': 1})['frame']['tick'] == 117
        reproduced = request(base, '/api/prepare-replay', original)
        assert len(reproduced['dashboard']['frames']) == 118
        assert request(base, '/api/state')['frame']['tick'] == 117
        with urllib.request.urlopen(base + '/', timeout=10) as response:
            assert response.status == 200 and b'network-map' in response.read()
        for forbidden in ['/dashboard_server.py', '/repair_agents_part1.py', '/../../repair_agents_part1.py']:
            try:
                urllib.request.urlopen(base + forbidden)
                raise AssertionError('Python source exposed')
            except urllib.error.HTTPError as error:
                assert error.code == 404
        print('HTTP API verified: start, step, reset, export, replay, input validation, and source isolation.')
    finally:
        stop_dashboard(server)
        worker.join(timeout=5)
    print('DASHBOARD INTEGRATION CHECKS PASSED')


if __name__ == '__main__':
    main()

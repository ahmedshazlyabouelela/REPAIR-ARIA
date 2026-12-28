"""Generate exact replay frames with the original agents, not a JS simulator."""
import json
from pathlib import Path
from dashboard_server import SCENARIOS, create_recording

if __name__ == '__main__':
    destination = Path(__file__).resolve().parent / 'dist/data'
    destination.mkdir(parents=True, exist_ok=True)
    for scenario in SCENARIOS:
        recording = create_recording(scenario)
        target = destination / (scenario + '.json')
        target.write_text(json.dumps(recording, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        summary = recording['summary']
        print(f"{scenario}: {summary['tasks_completed']}/{summary['tasks_total']} tasks; "
              f"{summary['ticks']} ticks; {len(recording['dashboard']['frames'])} frames; "
              f"{summary['invariant_violations']} invariant violations")

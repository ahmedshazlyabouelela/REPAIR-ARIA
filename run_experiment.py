"""Run the same engine and policy tools as the dashboard, from a terminal."""
import argparse
import json
from pathlib import Path

from course_lab import evaluate, market_lab, validate_batch
from dashboard_server import create_recording
from experiments import SCENARIOS


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    for cmd in ('run','compare','market'):
        p=sub.add_parser(cmd)
        if cmd=='market':
            p.add_argument('--input',type=Path,required=True,help='Market entries and number of slots')
        else:
            p.add_argument('--scenario',choices=SCENARIOS,default='recovery')
            p.add_argument('--experiment',type=Path,help='Full repair-experiment/1 JSON')
        if cmd=='compare': p.add_argument('--seeds',type=int,default=20)
        p.add_argument('--out',type=Path,required=True,help='Destination JSON')
    args=parser.parse_args()
    try:
        if args.action=='market':
            result=market_lab(json.loads(args.input.read_text(encoding='utf-8-sig')))
        else:
            raw=(json.loads(args.experiment.read_text(encoding='utf-8-sig')) if args.experiment
                 else {'scenario':args.scenario})
            if args.action=='run':
                result=create_recording(experiment=raw)
            else:
                exp,n=validate_batch({'experiment':raw,'seeds':args.seeds})
                result=evaluate(exp,n)
        args.out.parent.mkdir(exist_ok=True,parents=True)
        args.out.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')),encoding='utf-8')
    except (ValueError,OSError) as exc: parser.exit(2,str(exc)+'\n')
    print(args.out.resolve())
    if 'run_count' in result: print('Paired runs:',result['run_count'])
    if 'summary' in result:
        s=result['summary']
        print(f"Tasks {s['tasks_completed']}/{s['tasks_total']}; services {s['services_restored']}/3; {s['ticks']} ticks; {s['invariant_violations']} violations")


if __name__=='__main__': main()


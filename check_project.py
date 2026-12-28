"""Run the engine, dashboard, course, and optional host-firmware checks from one command."""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT=Path(__file__).resolve().parent

def run(argv):
    subprocess.run(argv,cwd=ROOT,check=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--firmware',action='store_true',help='Also test both sketches; requires g++ or clang++.')
    args=parser.parse_args()
    run([sys.executable,'verify_dashboard.py'])
    run([sys.executable,'verify_platform.py'])
    run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_*.py','-v'])
    if args.firmware:
        compiler=shutil.which('g++') or shutil.which('clang++')
        if not compiler:parser.exit(2,'Install g++ or clang++ for the host firmware checks.\n')
        with tempfile.TemporaryDirectory() as folder:
            for board in ('uno','esp32'):
                output=Path(folder)/('check_'+board+('.exe' if sys.platform=='win32' else ''))
                run([compiler,'-std=c++17','-Wall','-Wextra','-pedantic','-Itests/firmware',
                     'tests/firmware/check_'+board+'.cpp','-o',str(output)])
                run([str(output)])
    print('All requested checks passed.')

if __name__=='__main__':main()


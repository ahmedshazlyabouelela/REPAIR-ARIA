"""Run from Windows or a terminal. No secrets are written to disk."""
import sys,os,subprocess,shutil,getpass
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
if sys.version_info<(3,10):
    raise SystemExit('Install Python 3.10 or newer.')
if '--math' in sys.argv:
    subprocess.check_call([sys.executable,'-m','pip','install','scipy>=1.10','-r','requirements.txt'])
if '--local' in sys.argv:
    executable=shutil.which('ollama') or Path(os.getenv('LOCALAPPDATA','.'))/'Programs'/'Ollama'/'ollama.exe'
    if not Path(executable).exists():
        import webbrowser
        print('Install Ollama, start it, then run SETUP_LOCAL_AI.bat again.')
        webbrowser.open('https://ollama.com/download/windows')
        raise SystemExit(1)
    subprocess.check_call([str(executable),'pull',os.getenv('ARIA_LOCAL_MODEL','qwen2.5:3b')])
if '--cloud' in sys.argv and not os.getenv('OPENAI_API_KEY'):
    os.environ['OPENAI_API_KEY']=getpass.getpass('Optional OpenAI API key (hidden, current session only): ').strip()
from dashboard_server import DashboardHTTPServer
import webbrowser
try:server=DashboardHTTPServer(('127.0.0.1',8000))
except OSError:server=DashboardHTTPServer(('127.0.0.1',0))
url=f'http://127.0.0.1:{server.server_port}/#aria'
print('REPAIR / ARIA:',url,flush=True)
print('Choose the answer engine in the top menu. Keep this window open. Ctrl+C to stop.')
if '--no-browser' not in sys.argv:webbrowser.open(url,new=1)
try:server.serve_forever()
except KeyboardInterrupt:pass
finally:server.server_close()

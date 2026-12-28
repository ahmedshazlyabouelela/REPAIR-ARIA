"""Open the local REPAIR platform on an available port."""
import argparse
import webbrowser

from dashboard_server import DashboardHTTPServer


def main():
    parser = argparse.ArgumentParser(description='Open the REPAIR platform')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    try:
        server = DashboardHTTPServer(('127.0.0.1', args.port))
    except OSError:
        server = DashboardHTTPServer(('127.0.0.1', 0))
    url = f'http://127.0.0.1:{server.server_port}'
    print(f'REPAIR: {url}  (Ctrl+C to stop)', flush=True)
    if not args.no_browser:
        webbrowser.open(url, new=1)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()


#!/usr/bin/env python3
"""
Minimal HTTP API server that runs sort_downloads.py on demand.
Listens on port 8399.  Intended to run in a Docker container.

GET  /health        → 200 OK
POST /sort          → run sort with --move --dupes, return JSON
POST /sort?dry=1    → dry run, return JSON
"""

import json, subprocess, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

SCRIPT = '/scripts/sort_downloads.py'
HOST   = '0.0.0.0'
PORT   = 8399


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f'[sort-api] {fmt % args}', file=sys.stderr, flush=True)

    def send_json(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith('/health'):
            self.send_json(200, {'status': 'ok'})
        else:
            self.send_json(404, {'error': 'not found'})

    def do_POST(self):
        if not self.path.startswith('/sort'):
            self.send_json(404, {'error': 'not found'})
            return

        params = parse_qs(urlparse(self.path).query)
        dry_run = params.get('dry', ['0'])[0] == '1'

        cmd = [sys.executable, SCRIPT, '--dupes']
        if not dry_run:
            cmd.append('--move')

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            stdout = result.stdout
            stderr = result.stderr

            # Extract JSON result line
            sort_result = {}
            for line in stdout.splitlines():
                if line.startswith('JSON_RESULT:'):
                    try:
                        sort_result = json.loads(line[len('JSON_RESULT:'):])
                    except Exception:
                        pass

            self.send_json(200, {
                'success': result.returncode == 0,
                'dry_run': dry_run,
                'output': stdout[-2000:],
                'stderr': stderr[-500:] if stderr else '',
                **sort_result
            })
        except subprocess.TimeoutExpired:
            self.send_json(504, {'error': 'script timed out'})
        except Exception as e:
            self.send_json(500, {'error': str(e)})


if __name__ == '__main__':
    server = HTTPServer((HOST, PORT), Handler)
    print(f'[sort-api] Listening on {HOST}:{PORT}', flush=True)
    server.serve_forever()

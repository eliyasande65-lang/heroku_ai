#!/usr/bin/env python3
"""Tiny stand-in for llama-server (same flags, same /health and SSE chat API) for desktop tests."""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

args = sys.argv[1:]
port = int(args[args.index('--port') + 1])


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = b'{"status":"ok"}'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0))
        req = json.loads(self.rfile.read(n))
        last = req['messages'][-1]['content']
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Transfer-Encoding', 'chunked')
        self.end_headers()
        for w in ('You said: ' + last + ' (fake engine reply)').split(' '):
            data = 'data: ' + json.dumps({'choices': [{'delta': {'content': w + ' '}}]}) + '\n\n'
            chunk = data.encode()
            self.wfile.write(b'%x\r\n%s\r\n' % (len(chunk), chunk))
            self.wfile.flush()
            time.sleep(0.03)
        end = b'data: [DONE]\n\n'
        self.wfile.write(b'%x\r\n%s\r\n0\r\n\r\n' % (len(end), end))
        self.wfile.flush()


print('fake llama-server listening on', port, flush=True)
ThreadingHTTPServer(('127.0.0.1', port), H).serve_forever()

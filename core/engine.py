"""Runs llama.cpp's llama-server as a child process and streams chat from it."""
import http.client
import json
import os
import socket
import subprocess
import threading
import time

from . import android_bridge as ab

BIN_NAME = 'libllamaserver.so'  # named lib*.so so Android unpacks it somewhere executable


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Engine:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.log_path = os.path.join(data_dir, 'engine.log')
        self.proc = None
        self.port = None
        self.key = None
        self.last_error = ''
        self.lock = threading.Lock()

    # ------------------------------------------------------------ binary
    def binary_path(self):
        env = os.environ.get('HEROKU_LLAMA_SERVER')
        if env and os.path.isfile(env):
            return env
        d = ab.native_lib_dir()
        if d:
            p = os.path.join(d, BIN_NAME)
            if os.path.isfile(p) and os.path.getsize(p) > 0:
                return p
        return ''

    def has_binary(self):
        return bool(self.binary_path())

    # ------------------------------------------------------------ lifecycle
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def _health(self):
        try:
            c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=2)
            c.request('GET', '/health')
            ok = c.getresponse().status == 200
            c.close()
            return ok
        except Exception:
            return False

    def ensure(self, model_path, ctx, threads, timeout=240):
        """Start (or reuse) the server. Blocking: call from a worker thread. Returns bool."""
        with self.lock:
            key = (model_path, ctx, threads)
            if self.running() and self.key == key and self._health():
                return True
            self._stop_locked()
            binary = self.binary_path()
            if not binary:
                self.last_error = ('Engine not included in this build. Check the GitHub '
                                   'Actions "engine" job (Settings > Diagnostics shows details).')
                return False
            port = _free_port()
            cmd = [binary, '-m', model_path, '--host', '127.0.0.1', '--port', str(port),
                   '-c', str(ctx), '-t', str(threads), '-np', '1']
            env = os.environ.copy()
            libdir = os.path.dirname(binary)
            env['LD_LIBRARY_PATH'] = libdir + ':' + env.get('LD_LIBRARY_PATH', '')
            try:
                os.makedirs(self.data_dir, exist_ok=True)
                if os.path.exists(self.log_path) and os.path.getsize(self.log_path) > 200000:
                    os.remove(self.log_path)
                logf = open(self.log_path, 'ab')
                logf.write(('\n=== start %s ===\n%s\n' % (time.ctime(), ' '.join(cmd))).encode())
                logf.flush()
                self.proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT,
                                             env=env, cwd=self.data_dir)
                logf.close()  # the child keeps its own copy of the handle
            except Exception as e:
                self.last_error = 'Could not start the engine: %s' % e
                return False
            self.port = port
            deadline = time.time() + timeout
            while time.time() < deadline:
                code = self.proc.poll()
                if code is not None:
                    self.last_error = 'Engine exited (code %s). See Settings > Diagnostics.' % code
                    return False
                if self._health():
                    self.key = key
                    self.last_error = ''
                    return True
                time.sleep(0.4)
            self.last_error = 'Engine took too long to load the model.'
            self._stop_locked()
            return False

    def _stop_locked(self):
        p, self.proc, self.key = self.proc, None, None
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=3)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass

    def stop(self):
        with self.lock:
            self._stop_locked()

    # ------------------------------------------------------------ chat
    def stream_chat(self, messages, max_tokens=192, temperature=0.6, cancel=None):
        """Yield text pieces as they are generated."""
        if not self.running():
            raise RuntimeError('Engine is not running')
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=600)
        body = json.dumps({'messages': messages, 'stream': True, 'max_tokens': int(max_tokens),
                           'temperature': temperature, 'top_p': 0.9, 'repeat_penalty': 1.1,
                           'cache_prompt': True})
        try:
            conn.request('POST', '/v1/chat/completions', body, {'Content-Type': 'application/json'})
            resp = conn.getresponse()
            if resp.status != 200:
                raise RuntimeError('Engine error %d: %s' % (resp.status, resp.read()[:200].decode('utf-8', 'ignore')))
            while True:
                if cancel is not None and cancel.is_set():
                    break
                raw = resp.readline()
                if not raw:
                    break
                line = raw.decode('utf-8', 'ignore').strip()
                if not line.startswith('data:'):
                    continue
                data = line[5:].strip()
                if data == '[DONE]':
                    break
                try:
                    delta = json.loads(data)['choices'][0].get('delta', {}).get('content')
                except (ValueError, KeyError, IndexError):
                    continue
                if delta:
                    yield delta
        finally:
            conn.close()

    # ------------------------------------------------------------ diagnostics
    def log_tail(self, n=40):
        try:
            with open(self.log_path, 'rb') as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - 8000))
                return '\n'.join(f.read().decode('utf-8', 'ignore').splitlines()[-n:])
        except Exception:
            return '(no engine log yet)'

    def diagnostics(self):
        b = self.binary_path()
        lines = ['Engine binary: %s' % (b or 'NOT FOUND'),
                 'Native lib dir: %s' % (ab.native_lib_dir() or '-'),
                 'Device ABIs: %s' % (', '.join(ab.supported_abis()) or '-'),
                 'Running: %s' % self.running(),
                 'Last error: %s' % (self.last_error or '-'), '', '--- engine log ---', self.log_tail()]
        return '\n'.join(lines)

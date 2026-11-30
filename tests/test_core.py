"""Logic tests (no Kivy needed): python3 -m unittest discover -s tests -v"""
import http.server
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from core import engine, files, models, persona, router, store  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


class RouterTests(unittest.TestCase):
    ctx = {'name': 'heroku', 'apps': [{'label': 'Camera', 'package': 'demo.camera'}]}

    def test_creator(self):
        for q in ('who made you?', 'who created you', 'who is your developer'):
            self.assertIn('Elias Sande', router.handle(q, self.ctx))

    def test_troubleshooting_goes_to_model(self):
        for q in ('why is my battery draining so fast', 'free up ram', 'tell me a joke', 'hello',
                  'how long will my battery last'):
            self.assertIsNone(router.handle(q, self.ctx), q)

    def test_commands(self):
        self.assertIn('RAM', router.handle('ram', self.ctx))
        self.assertIn('40%', router.handle('brightness 40', self.ctx))
        self.assertIn('Opening Camera', router.handle('open camera', self.ctx))
        self.assertIsNone(router.handle('open a bakery', self.ctx))


class FilesTests(unittest.TestCase):
    def test_snippets(self):
        with tempfile.TemporaryDirectory() as d:
            fi = files.FileIndex(d)
            ok, _ = fi.add('notes.txt', 'Wifi password for the shop is mango123\nThe till opens at 8am.\n')
            self.assertTrue(ok)
            self.assertTrue(fi.relevant_snippets('what is the wifi password'))
            self.assertFalse(fi.relevant_snippets('tell me a joke'))
            self.assertFalse(fi.add('bin.dat', '\x00\x01\x02' * 500)[0])


class PersonaTests(unittest.TestCase):
    def test_prompt_and_trim(self):
        s = {'ai_name': 'Jarvis', 'tone': 'Brief', 'custom': 'Call me Boss'}
        sp = persona.system_prompt(s, 'battery 50%', ['Camera'], [])
        self.assertIn('Jarvis', sp)
        self.assertIn('Elias Sande', sp)
        self.assertIn('Call me Boss', sp)
        hist = [{'role': 'user', 'content': 'x' * 900} for _ in range(10)]
        msgs = persona.build_messages(sp, hist, 1024, 192)
        self.assertLess(sum(len(m['content']) for m in msgs), 1024 * 3.3)
        self.assertEqual(msgs[0]['role'], 'system')


class StoreTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            st = store.Store(d)
            st.set('ai_name', 'Bob')
            self.assertEqual(store.Store(d).get('ai_name'), 'Bob')
            c = st.new_chat()
            c['messages'].append({'role': 'user', 'content': 'hi'})
            c['title'] = 'hi'
            st.save_chat(c)
            self.assertEqual(st.list_chats()[0]['title'], 'hi')
            st.delete_chat(c['id'])
            self.assertEqual(st.list_chats(), [])


class EngineTests(unittest.TestCase):
    def test_fake_server_streaming(self):
        os.environ['HEROKU_LLAMA_SERVER'] = os.path.join(HERE, 'fake-llama-server.sh')
        with tempfile.TemporaryDirectory() as d:
            e = engine.Engine(d)
            try:
                self.assertTrue(e.ensure('/tmp/none.gguf', 1024, 2, timeout=20), e.last_error)
                out = ''.join(e.stream_chat([{'role': 'user', 'content': 'ping'}]))
                self.assertIn('You said: ping', out)
                self.assertTrue(e.ensure('/tmp/none.gguf', 1024, 2))  # reuse
                cancel = threading.Event()
                cancel.set()
                self.assertEqual(''.join(e.stream_chat([{'role': 'user', 'content': 'x'}], cancel=cancel)), '')
            finally:
                e.stop()
            self.assertFalse(e.running())


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_head(self):
        path = self.translate_path(self.path)
        if not os.path.isfile(path):
            self.send_error(404)
            return None
        size = os.path.getsize(path)
        rng = self.headers.get('Range')
        f = open(path, 'rb')
        if rng:
            start = int(rng.split('=')[1].split('-')[0])
            f.seek(start)
            self.send_response(206)
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, size - 1, size))
            self.send_header('Content-Length', str(size - start))
        else:
            self.send_response(200)
            self.send_header('Content-Length', str(size))
        self.end_headers()
        return f


class DownloaderTests(unittest.TestCase):
    def test_download_and_resume(self):
        with tempfile.TemporaryDirectory() as srv, tempfile.TemporaryDirectory() as dst:
            payload = os.urandom(3 * 1024 * 1024)
            with open(os.path.join(srv, 'm.gguf'), 'wb') as f:
                f.write(payload)
            httpd = http.server.ThreadingHTTPServer(
                ('127.0.0.1', 0), lambda *a, **k: RangeHandler(*a, directory=srv, **k))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            url = 'http://127.0.0.1:%d/m.gguf' % httpd.server_address[1]
            tier = {'key': 't', 'filename': 'm.gguf', 'min_bytes': 1000,
                    'urls': ['http://127.0.0.1:%d/missing.gguf' % httpd.server_address[1], url]}
            # simulate an interrupted earlier attempt for url #1 (index 1)
            with open(os.path.join(dst, 'm.gguf.1.part'), 'wb') as f:
                f.write(payload[:1_000_000])
            result = {}
            ev = threading.Event()

            def done(ok, info):
                result.update(ok=ok, info=info)
                ev.set()
            models.Downloader(tier, dst, lambda *a: None, done).start()
            self.assertTrue(ev.wait(30))
            self.assertTrue(result['ok'], result)
            with open(os.path.join(dst, 'm.gguf'), 'rb') as f:
                self.assertEqual(f.read(), payload)
            httpd.shutdown()


class TierTests(unittest.TestCase):
    def test_recommend(self):
        self.assertEqual(models.recommend_tier(1.0 * 1024 ** 3)['key'], 'turbo')
        self.assertEqual(models.recommend_tier(2.0 * 1024 ** 3)['key'], 'balanced')


if __name__ == '__main__':
    unittest.main()

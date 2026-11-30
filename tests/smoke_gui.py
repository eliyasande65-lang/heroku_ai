"""Desktop GUI smoke test: walks every screen, chats through the fake engine, saves screenshots.
Run: HEROKU_LLAMA_SERVER=tests/fake-llama-server.sh xvfb-run -s "-screen 0 420x860x24" python3 tests/smoke_gui.py"""
import os
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)
os.environ.setdefault('KIVY_NO_ARGS', '1')
from kivy.config import Config  # noqa: E402
Config.set('graphics', 'width', '420')
Config.set('graphics', 'height', '860')
from kivy.clock import Clock  # noqa: E402
from kivy.core.window import Window  # noqa: E402

import main as heroku_main  # noqa: E402

OUT = os.environ.get('SHOTS', '/tmp/shots')
os.makedirs(OUT, exist_ok=True)
errors = []


class T(heroku_main.HerokuApp):
    @property
    def user_data_dir(self):
        return self._tmp

    def build(self):
        self._tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self._tmp, 'models'), exist_ok=True)
        if os.environ.get('WITH_MODEL', '1') == '1':
            with open(os.path.join(self._tmp, 'models', 'smollm2-360m-instruct-q4_0.gguf'), 'wb') as f:
                f.truncate(160 * 1024 * 1024)
        return super().build()


def shot(name):
    app.root_widget.export_to_png(os.path.join(OUT, name + '.png'))


app = T()
steps = []


def step(delay):
    def deco(fn):
        steps.append((delay, fn))
        return fn
    return deco


def run_steps(dt=0):
    if not steps:
        app.stop()
        return
    delay, fn = steps.pop(0)

    def go(_):
        try:
            fn()
        except Exception as e:  # noqa
            import traceback
            traceback.print_exc()
            errors.append('%s: %s' % (fn.__name__, e))
        Clock.schedule_once(run_steps, 0.1)
    Clock.schedule_once(go, delay)


@step(1.0)
def s_dbg():
    r = app.root_widget
    print('WINDOW', Window.size, Window.dpi, 'root', r.pos, r.size, 'sm', r.ids.sm.pos, r.ids.sm.size, 'nav', r.ids.nav.pos, r.ids.nav.size)
    from kivy.metrics import Metrics
    print('density', Metrics.density, Metrics.dp)


@step(0.5)
def s_dbg2():
    app.go('chat')


@step(0.8)
def s_dbg3():
    scr = app.root_widget.ids.sm.get_screen('chat')
    print('DBG screen', scr.pos, scr.size, 'children', [(type(c).__name__, c.pos, c.size) for c in scr.children])
    bl = scr.children[0]
    print('DBG rows', [(type(c).__name__, [round(v) for v in c.pos], [round(v) for v in c.size]) for c in bl.children])
    print('DBG window softinput', Window.softinput_mode, 'kb', Window.keyboard_height, 'win.y?', getattr(Window, '_offset', None))


@step(0.1)
def s_back():
    app.go('home')


@step(0.5)
def s_home():
    print('current screen:', app.current)
    shot('01_home')


@step(0.3)
def s_chat():
    app.go('chat')


@step(0.8)
def s_chat_send():
    scr = app.root_widget.ids.sm.get_screen('chat')
    scr.send('battery')
    scr.send('who made you?')
    shot('02_chat_instant')


@step(0.8)
def s_chat_ai():
    scr = app.root_widget.ids.sm.get_screen('chat')
    scr.send('tell me a joke about phones')


@step(4.0)
def s_chat_done():
    scr = app.root_widget.ids.sm.get_screen('chat')
    msgs = app.chat['messages']
    print('chat messages:', [(m['role'], m['content'][:50]) for m in msgs])
    assert 'fake engine reply' in msgs[-1]['content'], msgs[-1]
    assert not scr.busy
    shot('03_chat_ai')


for name in ('history', 'settings', 'apps', 'files', 'setup', 'home'):
    def mk(n):
        def f():
            app.go(n)
        f.__name__ = 'go_' + n
        return f

    def mk_shot(n):
        def f():
            shot('10_' + n)
        f.__name__ = 'shot_' + n
        return f
    steps.append((0.4, mk(name)))
    steps.append((0.8, mk_shot(name)))


@step(0.2)
def s_names():
    app.store.set('ai_name', 'Jarvis')
    app.ai_name = 'Jarvis'
    shot('20_renamed')


Clock.schedule_once(run_steps, 0.5)
app.run()
print('ERRORS:', errors or 'none')
sys.exit(1 if errors else 0)

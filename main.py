"""Heroku - an offline phone houseboy. Developed by Elias Sande."""
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.properties import StringProperty

from core import models, persona, sysinfo
from core.engine import Engine
from core.files import FileIndex
from core.store import Store
from ui.screens import ChatBubble, ChatRow, Meter, RootLayout, ToggleRow  # noqa: F401  (also registers all screen classes)

BG = (0.965, 0.973, 0.969, 1)


class HerokuApp(App):
    ai_name = StringProperty('heroku')
    current = StringProperty('home')
    engine_status = StringProperty('')
    model_label = StringProperty('No model downloaded')

    # ------------------------------------------------------------ build
    def build(self):
        self.title = 'Heroku'
        Window.clearcolor = BG
        Window.softinput_mode = 'below_target'
        self.store = Store(self.user_data_dir)
        self.files = FileIndex(os.path.join(self.user_data_dir, 'files'))
        self.models_dir = os.path.join(self.user_data_dir, 'models')
        os.makedirs(self.models_dir, exist_ok=True)
        self.engine = Engine(self.user_data_dir)
        self.chat = None
        self.model_info = None
        self.ai_name = self.store.get('ai_name')
        Builder.load_file(os.path.join(HERE, 'ui', 'heroku.kv'))
        self.root_widget = RootLayout()
        Window.bind(on_keyboard=self._on_key)
        return self.root_widget

    def on_start(self):
        sm = self.root_widget.ids.sm
        sm.bind(current=lambda inst, v: setattr(self, 'current', v))
        self.refresh_model_state()
        if self.model_ready():
            sm.current = 'home'
            Clock.schedule_once(lambda dt: self.preload_engine(), 1.0)
        else:
            sm.current = 'setup'
            sm.get_screen('setup').on_pre_enter()

    def on_pause(self):
        if self.store.get('unload_bg'):
            threading.Thread(target=self.engine.stop, daemon=True).start()
            self.engine_status = ''
        return True

    def on_resume(self):
        if self.model_ready():
            self.preload_engine()

    def on_stop(self):
        self.engine.stop()

    # ------------------------------------------------------------ navigation
    def go(self, name):
        self.root_widget.ids.sm.current = name

    def _on_key(self, window, key, *args):
        if key != 27:  # Android back button
            return False
        if self.current in ('apps', 'files', 'setup'):
            self.go('settings' if self.current != 'setup' else 'home')
            return True
        if self.current != 'home':
            self.go('home')
            return True
        return False

    # ------------------------------------------------------------ model + engine
    def refresh_model_state(self):
        self.model_info = models.find_installed(self.models_dir, self.store.get('model_tier'))
        if self.model_info:
            t = self.model_info[0]
            self.model_label = '%s  -  %s (%s)' % (t['name'], t['model'], t['size_label'])
        else:
            self.model_label = 'No model downloaded'

    def model_ready(self):
        return self.model_info is not None

    def delete_model(self):
        if self.model_info:
            self.engine.stop()
            try:
                os.remove(self.model_info[1])
            except OSError:
                pass
        self.refresh_model_state()
        self.engine_status = ''

    def engine_params(self):
        ctx = int(self.store.get('ctx') or 1024)
        t = int(self.store.get('threads') or 0)
        if not t:
            t = max(1, min(4, os.cpu_count() or 2))
        return ctx, t

    def ensure_engine(self):
        """Blocking. Returns (ok, error_text)."""
        if not self.model_ready():
            return False, 'No model downloaded.'
        ctx, threads = self.engine_params()
        if not self.engine.running():
            Clock.schedule_once(lambda dt: setattr(self, 'engine_status', 'loading model...'), 0)
        ok = self.engine.ensure(self.model_info[1], ctx, threads)
        status = 'ready' if ok else 'engine problem'
        Clock.schedule_once(lambda dt: setattr(self, 'engine_status', status), 0)
        return ok, self.engine.last_error

    def preload_engine(self):
        if not self.model_ready() or not self.engine.has_binary():
            if self.model_ready():
                self.engine_status = 'engine missing'
            return
        threading.Thread(target=self.ensure_engine, daemon=True).start()

    # ------------------------------------------------------------ chats
    def ensure_chat(self):
        if self.chat is None:
            last = self.store.last_chat_id()
            self.chat = self.store.load_chat(last) if last else None
            if self.chat is None:
                self.chat = self.store.new_chat()

    def chat_add(self, role, content):
        self.ensure_chat()
        self.chat['messages'].append({'role': role, 'content': content})
        if role == 'user' and self.chat['title'] == 'New chat':
            self.chat['title'] = content.strip().replace('\n', ' ')[:40] or 'New chat'
        self.store.save_chat(self.chat)

    def new_chat(self):
        self.chat = self.store.new_chat()
        self.go('chat')
        screen = self.root_widget.ids.sm.get_screen('chat')
        screen.render()

    def open_chat(self, cid):
        c = self.store.load_chat(cid)
        if c:
            self.chat = c
        self.go('chat')
        self.root_widget.ids.sm.get_screen('chat').render()

    def router_ctx(self):
        return {'name': self.ai_name, 'apps': self.store.get('connected_apps')}

    def prompt_messages(self):
        s = self.store.settings
        ctx = int(s.get('ctx') or 1024)
        last_user = ''
        for m in reversed(self.chat['messages']):
            if m['role'] == 'user':
                last_user = m['content']
                break
        snippets = self.files.relevant_snippets(last_user, max_chars=min(650, int(ctx * 0.5))) if ctx >= 768 else []
        system = persona.system_prompt(s, sysinfo.snapshot_text(),
                                       [a['label'] for a in s.get('connected_apps')], snippets)
        return persona.build_messages(system, self.chat['messages'], ctx, int(s.get('max_tokens') or 192))


if __name__ == '__main__':
    HerokuApp().run()

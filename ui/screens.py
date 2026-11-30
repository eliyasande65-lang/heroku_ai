"""Screen classes. Layout lives in heroku.kv; behaviour lives here."""
import threading
import time

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from core import android_bridge, models, router, sysinfo


def A():
    return App.get_running_app()


def confirm(title, message, yes_text, on_yes):
    box = BoxLayout(orientation='vertical', padding=12, spacing=12)
    lbl = Label(text=message, halign='center', valign='middle')
    lbl.bind(size=lambda w, s: setattr(w, 'text_size', (s[0], None)))
    box.add_widget(lbl)
    row = BoxLayout(size_hint_y=None, height=48, spacing=10)
    pop = Popup(title=title, content=box, size_hint=(0.9, 0.42), auto_dismiss=True)
    no = Button(text='Cancel')
    yes = Button(text=yes_text)
    no.bind(on_release=lambda *_: pop.dismiss())

    def _yes(*_):
        pop.dismiss()
        on_yes()
    yes.bind(on_release=_yes)
    row.add_widget(no)
    row.add_widget(yes)
    box.add_widget(row)
    pop.open()
    return pop


def info_popup(title, text):
    sv = ScrollView()
    lbl = Label(text=text, size_hint_y=None, halign='left', valign='top', font_size='12sp')
    lbl.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
    lbl.bind(texture_size=lambda w, s: setattr(w, 'height', s[1]))
    sv.add_widget(lbl)
    Popup(title=title, content=sv, size_hint=(0.95, 0.85)).open()


class RootLayout(BoxLayout):
    def on_kv_post(self, base_widget):
        # Keep every screen exactly on top of the ScreenManager (screens are RelativeLayouts and
        # otherwise stay at the window origin, hiding the chat input under the bottom nav).
        sm = self.ids.sm

        def sync(*a):
            for scr in sm.screens:
                scr.pos = sm.pos
                scr.size = sm.size
        sm.bind(pos=sync, size=sync, current=lambda *a: Clock.schedule_once(sync, 0))
        Clock.schedule_once(sync, 0)


class ChatBubble(BoxLayout):
    text = StringProperty('')
    mine = BooleanProperty(False)


class ChatRow(BoxLayout):
    title = StringProperty('')


class ToggleRow(BoxLayout):
    title = StringProperty('')
    active = BooleanProperty(False)


class Meter(Widget):
    """Rounded progress bar. value is 0..1."""
    value = NumericProperty(0)
    bar_color = ListProperty([0.07, 0.64, 0.56, 1])


# ====================================================================== setup / download
class SetupScreen(Screen):
    intro = StringProperty('')
    progress_text = StringProperty('')
    downloading = BooleanProperty(False)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.buttons = {}
        self.dl = None

    def on_pre_enter(self, *a):
        if 'tiers' not in self.ids:  # first screen fires this before its kv rules are applied
            return
        box = self.ids.tiers
        r = sysinfo.ram()
        rec = models.recommend_tier(r['total'])
        gb = r['total'] / (1024.0 ** 3) if r['total'] else 0
        self.intro = ("To chat offline, I need a small language model on your phone. "
                      "Your phone has about %.1f GB of RAM, so I recommend %s." % (gb, rec['name']))
        if not self.downloading:
            box.clear_widgets()
            self.buttons = {}
            for t in models.TIERS:
                tag = '   (recommended)' if t is rec else ''
                b = Factory.TierButton(text='%s  -  %s  -  %s%s\n%s' % (
                    t['name'], t['model'], t['size_label'], tag, t['desc']))
                self.buttons[t['key']] = b
                box.add_widget(b)
            self.buttons[rec['key']].state = 'down'
            self.progress_text = ''
            self.ids.meter.value = 0

    def selected_tier(self):
        for k, b in self.buttons.items():
            if b.state == 'down':
                return models.tier_by_key(k)
        return models.tier_by_key('balanced')

    def on_go(self):
        if self.downloading:
            if self.dl:
                self.dl.cancel()
            return
        tier = self.selected_tier()
        confirm('Download model?',
                'Download %s (%s, %s)?\nUse Wi-Fi if you can. It only happens once.' % (
                    tier['model'], tier['name'], tier['size_label']),
                'Download', lambda: self._start(tier))

    def on_later(self):
        A().go('home')

    def _start(self, tier):
        app = A()
        self._tier = tier
        self.downloading = True
        for b in self.buttons.values():
            b.disabled = True
        self.progress_text = 'Starting download...'
        self.dl = models.Downloader(tier, app.models_dir, self._progress_cb, self._done_cb)
        self.dl.start()

    def _progress_cb(self, done, total, speed):
        Clock.schedule_once(lambda dt: self._progress(done, total, speed), 0)

    def _progress(self, done, total, speed):
        frac = (done / float(total)) if total else 0
        Animation(value=frac, d=0.25).start(self.ids.meter)
        txt = '%d MB' % (done / 1048576)
        if total:
            txt += ' / %d MB  (%d%%)' % (total / 1048576, frac * 100)
        if speed:
            txt += '   %.1f MB/s' % (speed / 1048576)
        self.progress_text = txt

    def _done_cb(self, ok, info):
        Clock.schedule_once(lambda dt: self._finished(ok, info), 0)

    def _finished(self, ok, info):
        app = A()
        self.downloading = False
        for b in self.buttons.values():
            b.disabled = False
        if ok:
            app.store.set('model_tier', self._tier['key'])
            app.refresh_model_state()
            app.engine.stop()
            app.preload_engine()
            self.progress_text = 'Model ready!'
            app.go('chat')
        else:
            self.progress_text = info


# ====================================================================== dashboard
class DashboardScreen(Screen):
    summary = StringProperty('')
    batt_big = StringProperty('--')
    batt_state = StringProperty('')
    batt_tip = StringProperty('')
    ram_big = StringProperty('')
    ram_tip = StringProperty('')
    stor_big = StringProperty('')
    bright = NumericProperty(50)
    need_perm = BooleanProperty(False)

    def __init__(self, **kw):
        super().__init__(**kw)
        self._ev = None
        self._last_applied = -1

    def on_pre_enter(self, *a):
        self.refresh()
        if self._ev is None:
            self._ev = Clock.schedule_interval(lambda dt: self.refresh(), 4)

    def on_leave(self, *a):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None

    def _color(self, pct):
        if pct >= 90:
            return (0.85, 0.25, 0.3, 1)
        if pct >= 75:
            return (0.95, 0.65, 0.2, 1)
        return (0.07, 0.64, 0.56, 1)

    def refresh(self):
        b, r, s = sysinfo.battery(), sysinfo.ram(), sysinfo.storage()
        if b['ok']:
            self.batt_big = '%d%%' % b['level']
            self.batt_state = '%s  -  %.0f C' % (b['status'], b['temp'])
            Animation(value=b['level'] / 100.0, d=0.4).start(self.ids.batt_meter)
            low = b['level'] < 15 and not b['charging']
            mid = b['level'] < 30 and not b['charging']
            self.ids.batt_meter.bar_color = ((0.85, 0.25, 0.3, 1) if low else
                                             (0.95, 0.65, 0.2, 1) if mid else (0.07, 0.64, 0.56, 1))
        else:
            self.batt_big, self.batt_state = '--', 'unavailable'
        self.batt_tip = sysinfo.battery_guidance(b)
        if r['total']:
            self.ram_big = '%s free of %s' % (sysinfo.fmt_bytes(r['avail']), sysinfo.fmt_bytes(r['total']))
            Animation(value=r['pct_used'] / 100.0, d=0.4).start(self.ids.ram_meter)
            self.ids.ram_meter.bar_color = self._color(r['pct_used'])
        self.ram_tip = sysinfo.ram_guidance(r)
        if s['total']:
            self.stor_big = '%s free of %s' % (sysinfo.fmt_bytes(s['free']), sysinfo.fmt_bytes(s['total']))
            Animation(value=s['pct_used'] / 100.0, d=0.4).start(self.ids.stor_meter)
            self.ids.stor_meter.bar_color = self._color(s['pct_used'])
        self.need_perm = not sysinfo.can_write_settings()
        cur = sysinfo.get_brightness()
        self._last_applied = cur
        self.bright = cur
        self.summary = 'Updated %s' % time.strftime('%H:%M:%S')

    def on_slider(self, value):
        v = int(value)
        if v == self._last_applied:
            return
        Clock.unschedule(self._apply)
        self._pending = v
        Clock.schedule_once(self._apply, 0.35)

    def _apply(self, dt):
        if not sysinfo.can_write_settings():
            self.need_perm = True
            return
        ok, _ = sysinfo.set_brightness(self._pending)
        if ok:
            self._last_applied = self._pending

    def grant(self):
        sysinfo.open_write_settings()

    def ask(self, text):
        A().go('chat')
        Clock.schedule_once(lambda dt: A().root_widget.ids.sm.get_screen('chat').send(text), 0.3)


# ====================================================================== chat
class ChatScreen(Screen):
    busy = BooleanProperty(False)
    no_model = BooleanProperty(True)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.cancel = threading.Event()

    def on_pre_enter(self, *a):
        app = A()
        app.ensure_chat()
        self.no_model = not app.model_ready()
        self.render()
        if app.model_ready():
            app.preload_engine()

    def greeting(self):
        return ("Hey! I'm %s. Ask me about your battery, RAM or brightness, "
                "or just chat about anything." % A().ai_name)

    def render(self):
        app = A()
        box = self.ids.msgs
        box.clear_widgets()
        msgs = app.chat['messages']
        if not msgs:
            self.add_bubble(self.greeting(), False)
        for m in msgs:
            self.add_bubble(m['content'], m['role'] == 'user')
        self.scroll_down()

    def add_bubble(self, text, mine):
        b = Factory.ChatBubble(text=text, mine=mine)
        b.opacity = 0
        self.ids.msgs.add_widget(b)
        Animation(opacity=1, d=0.18).start(b)
        self.scroll_down()
        return b

    def scroll_down(self):
        Clock.schedule_once(lambda dt: setattr(self.ids.scroll, 'scroll_y', 0), 0.06)

    def on_send_button(self):
        if self.busy:
            self.cancel.set()
        else:
            self.send()

    def send(self, text=None):
        app = A()
        text = (text if text is not None else self.ids.inp.text).strip()
        if not text or self.busy:
            return
        self.ids.inp.text = ''
        Clock.schedule_once(lambda dt: setattr(self.ids.inp, 'focus', True), 0.05)
        if len(app.chat['messages']) == 0:
            self.ids.msgs.clear_widgets()
        app.chat_add('user', text)
        self.add_bubble(text, True)
        quick = router.handle(text, app.router_ctx())
        if quick is not None:
            app.chat_add('assistant', quick)
            self.add_bubble(quick, False)
            return
        if not app.model_ready():
            msg = 'I need my model first. Tap Download above and I will be ready in a minute.'
            self.add_bubble(msg, False)
            self.no_model = True
            return
        bubble = self.add_bubble('...', False)
        self.busy = True
        self.cancel = threading.Event()
        threading.Thread(target=self._generate, args=(bubble, self.cancel), daemon=True).start()

    def _generate(self, bubble, cancel):
        app = A()
        acc = ''
        err = ''
        try:
            ok, e = app.ensure_engine()
            if not ok:
                raise RuntimeError(e)
            msgs = app.prompt_messages()
            last = 0.0
            for piece in app.engine.stream_chat(msgs, max_tokens=app.store.get('max_tokens'), cancel=cancel):
                acc += piece
                now = time.time()
                if now - last > 0.07:
                    last = now
                    Clock.schedule_once(lambda dt, a=acc: self._set(bubble, a), 0)
        except Exception as ex:
            err = str(ex)
        Clock.schedule_once(lambda dt: self._finish(bubble, acc, err), 0)

    def _set(self, bubble, text):
        bubble.text = text
        self.scroll_down()

    def _finish(self, bubble, acc, err):
        app = A()
        self.busy = False
        acc = acc.strip()
        if err and not acc:
            acc = "Hmm, my engine hit a problem: %s" % err
            bubble.text = acc
            return
        if not acc:
            acc = '(no reply, try again)'
        bubble.text = acc
        app.chat_add('assistant', acc)
        self.scroll_down()


# ====================================================================== history
class HistoryScreen(Screen):
    def on_pre_enter(self, *a):
        app = A()
        rows = self.ids.rows
        rows.clear_widgets()
        chats = app.store.list_chats()
        if not chats:
            rows.add_widget(Factory.Muted(text='No chats yet. Say hi in the Chat tab!'))
            return
        for c in chats:
            when = time.strftime('%d %b, %H:%M', time.localtime(c['updated']))
            row = Factory.ChatRow(title='%s\n%s' % (c['title'][:42], when))
            row.ids.open_btn.bind(on_release=lambda w, cid=c['id']: app.open_chat(cid))
            row.ids.del_btn.bind(on_release=lambda w, cid=c['id']: self._delete(cid))
            rows.add_widget(row)

    def _delete(self, cid):
        app = A()
        app.store.delete_chat(cid)
        if app.chat and app.chat['id'] == cid:
            app.chat = None
        self.on_pre_enter()


# ====================================================================== settings
class SettingsScreen(Screen):
    max_tokens = NumericProperty(192)
    file_count = NumericProperty(0)
    app_count = NumericProperty(0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self._loading = False

    def on_pre_enter(self, *a):
        app = A()
        s = app.store
        self._loading = True
        self.ids.ai_name.text = s.get('ai_name')
        self.ids.tone.text = s.get('tone')
        self.ids.custom.text = s.get('custom')
        self.max_tokens = s.get('max_tokens')
        self.ids.ctx.text = str(s.get('ctx'))
        t = s.get('threads')
        self.ids.threads.text = 'Auto' if not t else str(t)
        self.ids.unload.active = bool(s.get('unload_bg'))
        self.file_count = len(app.files.list())
        self.app_count = len(s.get('connected_apps'))
        Clock.schedule_once(lambda dt: setattr(self, '_loading', False), 0.2)

    def _save(self, key, val):
        if not self._loading:
            A().store.set(key, val)

    def save_name(self, text):
        text = text.strip() or 'heroku'
        self._save('ai_name', text)
        if not self._loading:
            A().ai_name = text

    def save_tone(self, text):
        self._save('tone', text)

    def save_custom(self, text):
        self._save('custom', text.strip())

    def save_tokens(self, value):
        self.max_tokens = int(value)
        self._save('max_tokens', int(value))

    def save_ctx(self, text):
        if text.isdigit():
            self._save('ctx', int(text))

    def save_threads(self, text):
        self._save('threads', 0 if text == 'Auto' else int(text))

    def save_unload(self, active):
        self._save('unload_bg', bool(active))

    def ask_delete_model(self):
        app = A()
        if not app.model_ready():
            info_popup('Model', 'There is no downloaded model to delete.')
            return
        confirm('Delete model?', 'This frees storage, but chat will need a new download.',
                'Delete', app.delete_model)

    def ask_clear_chats(self):
        app = A()

        def go():
            app.store.clear_all()
            app.chat = None
        confirm('Delete all chats?', 'Your whole chat history will be removed from this phone.', 'Delete', go)

    def show_diagnostics(self):
        app = A()
        text = 'Device: %s\nModel: %s\n\n%s' % (sysinfo.device_line(), app.model_label,
                                                 app.engine.diagnostics())
        info_popup('Engine diagnostics', text)


# ====================================================================== connected apps
class AppsScreen(Screen):
    state_text = StringProperty('')

    def __init__(self, **kw):
        super().__init__(**kw)
        self.all_apps = None

    def on_pre_enter(self, *a):
        self.ids.search.text = ''
        if self.all_apps is None:
            self.state_text = 'Loading apps...'
            threading.Thread(target=self._load, daemon=True).start()
        else:
            self.rebuild('')

    def _load(self):
        apps = sysinfo.list_apps()
        Clock.schedule_once(lambda dt: self._loaded(apps), 0)

    def _loaded(self, apps):
        self.all_apps = apps
        self.rebuild(self.ids.search.text)

    def rebuild(self, query):
        rows = self.ids.rows
        rows.clear_widgets()
        if self.all_apps is None:
            return
        app = A()
        connected = {a['package'] for a in app.store.get('connected_apps')}
        q = (query or '').strip().lower()
        shown = [(l, p) for l, p in self.all_apps if q in l.lower()]
        if not self.all_apps:
            self.state_text = ('No apps found. On some phones Android hides the app list; '
                               'you can still chat normally.')
        else:
            self.state_text = '%d connected' % len(connected)
        for label, pkg in shown:
            row = Factory.ToggleRow(title=label, active=(pkg in connected))
            row.ids.sw.bind(active=lambda w, v, l=label, p=pkg: self._toggle(l, p, v))
            rows.add_widget(row)

    def _toggle(self, label, pkg, on):
        app = A()
        cur = [a for a in app.store.get('connected_apps') if a['package'] != pkg]
        if on:
            cur.append({'label': label, 'package': pkg})
        app.store.set('connected_apps', cur)
        self.state_text = '%d connected' % len(cur)


# ====================================================================== connected files
class FilesScreen(Screen):
    state_text = StringProperty('')

    def on_pre_enter(self, *a):
        self.refresh()

    def refresh(self):
        app = A()
        rows = self.ids.rows
        rows.clear_widgets()
        files = app.files.list()
        if not files:
            self.state_text = 'No files connected yet.'
        for name, size in files:
            row = Factory.ChatRow(title='%s\n%d KB' % (name[:40], max(1, size // 1024)))
            row.ids.open_btn.disabled = True
            row.ids.del_btn.text = 'Remove'
            row.ids.del_btn.bind(on_release=lambda w, n=name: self._remove(n))
            rows.add_widget(row)

    def _remove(self, name):
        A().files.remove(name)
        self.state_text = 'Removed %s.' % name
        self.refresh()

    def add_files(self):
        started = android_bridge.pick_text_files(self._picked)
        if not started:
            self.state_text = 'The file picker only works on the phone.'

    def _picked(self, items):
        app = A()
        if not items:
            self.state_text = 'No file added.'
            return
        msgs = []
        for name, text in items:
            ok, msg = app.files.add(name, text)
            msgs.append(msg)
        self.state_text = ' '.join(msgs)
        self.refresh()

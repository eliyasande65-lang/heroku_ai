"""Heroku — polished offline-first phone companion. Developer: Elias Sande."""
import os
import sqlite3
from datetime import datetime

from kivy.app import App
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.widget import Widget

BG = get_color_from_hex("#0B0B13")
SURFACE = get_color_from_hex("#141421")
CARD = get_color_from_hex("#19182A")
CARD2 = get_color_from_hex("#211E37")
ACCENT = get_color_from_hex("#9A86FF")
ACCENT2 = get_color_from_hex("#6D59E8")
TEXT = get_color_from_hex("#F7F5FF")
MUTED = get_color_from_hex("#A6A1BC")
GREEN = get_color_from_hex("#8BE0B1")
BORDER = get_color_from_hex("#302B47")


def label(text="", size=15, color=TEXT, bold=False, **kwargs):
    # Allow individual labels to override alignment without duplicate kwargs.
    kwargs.setdefault("halign", "left")
    kwargs.setdefault("valign", "middle")
    w = Label(text=text, font_size=dp(size), color=color, bold=bold, **kwargs)
    w.bind(size=lambda obj, val: setattr(obj, "text_size", (val[0], None)))
    return w


class Panel(BoxLayout):
    def __init__(self, color=CARD, radius=dp(20), **kwargs):
        super().__init__(**kwargs)
        self._panel_color = color
        self._radius = radius
        with self.canvas.before:
            self._bg_color = Color(*color)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[radius])
        self.bind(pos=self._paint, size=self._paint)

    def _paint(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size


class ActionButton(Button):
    def __init__(self, text, callback=None, kind="primary", **kwargs):
        self.kind = kind
        bg = ACCENT2 if kind == "primary" else CARD2 if kind == "secondary" else SURFACE
        fg = TEXT if kind != "quiet" else MUTED
        super().__init__(text=text, color=fg, font_size=dp(14), bold=True,
                         background_normal="", background_down="", background_color=(0, 0, 0, 0),
                         size_hint_y=None, height=dp(kwargs.pop("height", 50)), **kwargs)
        with self.canvas.before:
            self._c = Color(*bg)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(15)])
        self.bind(pos=self._update, size=self._update)
        if callback:
            self.bind(on_release=lambda *_: callback())

    def _update(self, *_):
        self._r.pos = self.pos
        self._r.size = self.size


class Store:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, role TEXT, body TEXT, created TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS prefs (key TEXT PRIMARY KEY, value TEXT)")
        self.db.commit()

    def get(self, key, default=""):
        row = self.db.execute("SELECT value FROM prefs WHERE key=?", (key,)).fetchone()
        return row[0] if row else default

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO prefs(key,value) VALUES(?,?)", (key, str(value)))
        self.db.commit()

    def add_message(self, role, body):
        self.db.execute("INSERT INTO messages(role,body,created) VALUES(?,?,?)",
                        (role, body, datetime.now().isoformat(timespec="seconds")))
        self.db.commit()

    def history(self, limit=100):
        return self.db.execute("SELECT role,body FROM messages ORDER BY id DESC LIMIT ?", (limit,)).fetchall()[::-1]


class BaseScreen(Screen):
    def page(self):
        root = BoxLayout(orientation="vertical", spacing=dp(14), padding=[dp(18), dp(16), dp(18), dp(14)])
        with root.canvas.before:
            Color(*BG)
            self._page_bg = RoundedRectangle(pos=root.pos, size=root.size, radius=[0])
        root.bind(pos=lambda obj, val: setattr(self._page_bg, "pos", val),
                  size=lambda obj, val: setattr(self._page_bg, "size", val))
        self.root_box = root
        return root

    def heading(self, title, subtitle):
        box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(64), spacing=dp(3))
        box.add_widget(label(title, 25, TEXT, True))
        box.add_widget(label(subtitle, 12, MUTED))
        return box

    def nav(self, active="chat"):
        app = App.get_running_app()
        row = Panel(color=SURFACE, size_hint_y=None, height=dp(58), padding=[dp(6), dp(5)], spacing=dp(4))
        for key, caption, icon in (("chat", "Chat", "✦"), ("phone", "Phone", "▣"), ("settings", "Settings", "⚙")):
            b = Button(text=icon + "  " + caption, font_size=dp(12), bold=(key == active),
                       color=ACCENT if key == active else MUTED, background_normal="",
                       background_color=(0, 0, 0, 0))
            b.bind(on_release=lambda _, dest=key: setattr(app.manager, "current", dest))
            row.add_widget(b)
        return row

    def scroll_area(self):
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3), scroll_type=["bars", "content"])
        content = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None, padding=[0, 0, 0, dp(8)])
        content.bind(minimum_height=content.setter("height"))
        scroll.add_widget(content)
        return scroll, content


class SetupScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        root = self.page()
        root.add_widget(Widget(size_hint_y=0.12))
        brand = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(110), spacing=dp(8))
        brand.add_widget(label("HEROKU", 30, TEXT, True))
        brand.add_widget(label("Your phone. Your companion. Your privacy.", 14, MUTED))
        root.add_widget(brand)
        card = Panel(orientation="vertical", padding=dp(20), spacing=dp(14), size_hint_y=None, height=dp(290))
        card.add_widget(label("A little introduction", 20, TEXT, True))
        card.add_widget(label("Heroku is built to be a friendly offline phone companion — ready to chat, help you understand your device, and keep your conversations on your phone.", 14, MUTED))
        card.add_widget(label("Before we begin", 14, ACCENT, True))
        card.add_widget(label("The language model will need to be downloaded once. Chat stays locked until you approve that download. This build is still preparing its verified ARMv7 model package.", 13, MUTED))
        root.add_widget(card)
        root.add_widget(ActionButton("I understand — continue", self.approve))
        root.add_widget(ActionButton("Not now", App.get_running_app().stop, "secondary"))
        root.add_widget(Widget(size_hint_y=0.1))
        root.add_widget(label("Created by Elias Sande", 11, MUTED, text_size=(dp(300), None), halign="center", size_hint_y=None, height=dp(22)))
        self.add_widget(root)

    def approve(self):
        app = App.get_running_app()
        app.store.set("model_download_approved", "1")
        app.manager.current = "chat"


class ChatScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        app = App.get_running_app()
        root = self.page()
        top = BoxLayout(size_hint_y=None, height=dp(58), spacing=dp(10))
        avatar = Panel(color=CARD2, size_hint=(None, None), size=(dp(44), dp(44)))
        avatar.add_widget(label("✦", 23, ACCENT, True, halign="center"))
        top.add_widget(avatar)
        info = BoxLayout(orientation="vertical", spacing=dp(1))
        info.add_widget(label(app.store.get("assistant_name", "Heroku"), 19, TEXT, True))
        info.add_widget(label("OFFLINE COMPANION  •  MODEL PENDING", 9, MUTED))
        top.add_widget(info)
        top.add_widget(label("●", 12, GREEN, True, size_hint=(None, None), size=(dp(20), dp(30))))
        root.add_widget(top)

        welcome = Panel(orientation="vertical", padding=dp(16), spacing=dp(8), size_hint_y=None, height=dp(154))
        welcome.add_widget(label("Good to have you here.", 19, TEXT, True))
        welcome.add_widget(label("I'm your phone's little houseboy. Ask me anything, tell me what's on your mind, or let's just keep the conversation going.", 14, MUTED))
        welcome.add_widget(label("✦  Private by design  ·  Chat history stays on this device", 10, ACCENT))
        root.add_widget(welcome)

        scroll, self.messages = self.scroll_area()
        for role, body in app.store.history():
            self.add_bubble(role, body)
        root.add_widget(scroll)
        self.scroll = scroll

        composer = Panel(size_hint_y=None, height=dp(60), padding=[dp(8), dp(6)], spacing=dp(8), color=CARD2)
        self.entry = TextInput(hint_text="Message Heroku…", multiline=False, font_size=dp(14),
                               background_normal="", background_active="", background_color=(0, 0, 0, 0),
                               foreground_color=TEXT, hint_text_color=MUTED, cursor_color=ACCENT,
                               padding=[dp(12), dp(10)])
        self.entry.bind(on_text_validate=lambda *_: self.send())
        composer.add_widget(self.entry)
        composer.add_widget(ActionButton("➤", self.send, height=46, size_hint_x=None, width=dp(48)))
        root.add_widget(composer)
        root.add_widget(self.nav("chat"))
        self.add_widget(root)

    def add_bubble(self, role, body):
        mine = role == "user"
        bubble = Panel(color=CARD2 if mine else CARD, orientation="vertical",
                       padding=[dp(14), dp(10)], size_hint=(0.92, None))
        bubble.add_widget(label(body, 14, TEXT if mine else MUTED))
        bubble.bind(minimum_height=bubble.setter("height"))
        line = BoxLayout(size_hint_y=None, height=dp(8))
        if mine:
            line.add_widget(Widget())
        line.add_widget(bubble)
        if not mine:
            line.add_widget(Widget())
        self.messages.add_widget(line)

    def send(self):
        text = self.entry.text.strip()
        if not text:
            return
        app = App.get_running_app()
        app.store.add_message("user", text)
        self.add_bubble("user", text)
        self.entry.text = ""
        reply = ("I'm here with you 😊 The offline language model isn't installed in this build yet, "
                 "so I can't generate a real AI answer just now. The chat interface and local history are ready; "
                 "the model will be enabled after the ARMv7 runtime is verified.")
        app.store.add_message("assistant", reply)
        self.add_bubble("assistant", reply)


class PhoneScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        root = self.page()
        root.add_widget(self.heading("Phone overview", "A clear look at your device"))
        scroll, content = self.scroll_area()
        hero = Panel(orientation="vertical", padding=dp(18), spacing=dp(10), size_hint_y=None, height=dp(176))
        hero.add_widget(label("DEVICE STATUS", 11, ACCENT, True))
        hero.add_widget(label("Your phone, at a glance", 20, TEXT, True))
        hero.add_widget(label("Battery and memory readings will appear here when the Android bridge is connected.", 13, MUTED))
        hero.add_widget(label("LIVE DEVICE ACCESS · IN DEVELOPMENT", 10, MUTED))
        content.add_widget(hero)
        for title, desc, icon in (("Battery", "Charge level, charging state and battery care tips", "◉"),
                                  ("Memory", "RAM usage and simple ways to free up space", "▤"),
                                  ("Brightness", "Brightness guidance and safe screen adjustments", "☼"),
                                  ("Troubleshooting", "Talk through phone problems step by step", "⌁")):
            card = Panel(orientation="horizontal", padding=dp(15), spacing=dp(12), size_hint_y=None, height=dp(92))
            card.add_widget(label(icon, 24, ACCENT, True, size_hint_x=None, width=dp(36)))
            text_box = BoxLayout(orientation="vertical", spacing=dp(4))
            text_box.add_widget(label(title, 16, TEXT, True))
            text_box.add_widget(label(desc, 12, MUTED))
            card.add_widget(text_box)
            content.add_widget(card)
        content.add_widget(ActionButton("Ask Heroku about my phone", lambda: setattr(App.get_running_app().manager, "current", "chat")))
        root.add_widget(scroll)
        root.add_widget(self.nav("phone"))
        self.add_widget(root)


class SettingsScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        app = App.get_running_app()
        root = self.page()
        root.add_widget(self.heading("Settings", "Make your companion feel like yours"))
        scroll, content = self.scroll_area()
        identity = Panel(orientation="vertical", padding=dp(16), spacing=dp(10), size_hint_y=None, height=dp(142))
        identity.add_widget(label("YOUR ASSISTANT", 11, ACCENT, True))
        identity.add_widget(label("Assistant name", 13, MUTED))
        self.name = TextInput(text=app.store.get("assistant_name", "Heroku"), multiline=False,
                              size_hint_y=None, height=dp(44), background_normal="", background_active="",
                              background_color=CARD2, foreground_color=TEXT, cursor_color=ACCENT,
                              padding=[dp(12), dp(10)])
        identity.add_widget(self.name)
        content.add_widget(identity)
        personality = Panel(orientation="vertical", padding=dp(16), spacing=dp(10), size_hint_y=None, height=dp(220))
        personality.add_widget(label("PERSONALITY", 11, ACCENT, True))
        personality.add_widget(label("Tell Heroku how you like to talk", 15, TEXT, True))
        self.personality = TextInput(text=app.store.get("personality", "Friendly, casual, helpful, and honest."),
                                     multiline=True, background_normal="", background_active="",
                                     background_color=CARD2, foreground_color=TEXT, cursor_color=ACCENT,
                                     padding=dp(12))
        personality.add_widget(self.personality)
        content.add_widget(personality)
        content.add_widget(ActionButton("Save personalization", self.save))
        connections = Panel(orientation="vertical", padding=dp(16), spacing=dp(8), size_hint_y=None, height=dp(112))
        connections.add_widget(label("FILES & APPS", 11, ACCENT, True))
        connections.add_widget(label("Connect files or apps using Android's permission-based picker.", 13, MUTED))
        connections.add_widget(ActionButton("Connections (coming soon)", lambda: app.notice("File and app access will be added with explicit Android permissions."), "secondary", height=42))
        content.add_widget(connections)
        content.add_widget(ActionButton("Clear chat history", self.clear_history, "secondary"))
        content.add_widget(ActionButton("Back to chat", lambda: setattr(app.manager, "current", "chat"), "quiet"))
        root.add_widget(scroll)
        root.add_widget(self.nav("settings"))
        self.add_widget(root)

    def save(self):
        app = App.get_running_app()
        app.store.set("assistant_name", self.name.text.strip() or "Heroku")
        app.store.set("personality", self.personality.text.strip())
        app.notice("Personalization saved.")

    def clear_history(self):
        app = App.get_running_app()
        app.store.db.execute("DELETE FROM messages")
        app.store.db.commit()
        app.notice("Chat history cleared.")


class HerokuApp(App):
    def build(self):
        self.title = "Heroku"
        self.manager = ScreenManager()
        self.store = Store(os.path.join(self.user_data_dir, "heroku.sqlite3"))
        for name, screen in (("setup", SetupScreen), ("chat", ChatScreen),
                             ("phone", PhoneScreen), ("settings", SettingsScreen)):
            self.manager.add_widget(screen(name=name))
        self.manager.current = "chat" if self.store.get("model_download_approved") == "1" else "setup"
        return self.manager

    def notice(self, message):
        # Show a small in-app status without pretending to complete unavailable actions.
        self.title = "Heroku · " + message


if __name__ == "__main__":
    HerokuApp().run()

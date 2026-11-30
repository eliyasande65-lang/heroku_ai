"""Heroku — offline-first mobile phone houseboy. Developer: Elias Sande."""
import json
import os
import sqlite3
from datetime import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.utils import get_color_from_hex

BG = get_color_from_hex("#11101b")
PANEL = get_color_from_hex("#1a1535")
ACCENT = get_color_from_hex("#8c7cff")
TEXT = get_color_from_hex("#f5f3ff")
MUTED = get_color_from_hex("#b7b2ce")


def make_label(text, size=16, color=TEXT, **kwargs):
    return Label(text=text, font_size=dp(size), color=color, halign="left",
                valign="middle", **kwargs)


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
    def shell(self, title, subtitle=""):
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        header = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(66))
        header.add_widget(make_label(title, 24, TEXT, bold=True))
        if subtitle:
            header.add_widget(make_label(subtitle, 12, MUTED))
        root.add_widget(header)
        self.root_box = root
        return root

    def btn(self, text, callback, height=48):
        b = Button(text=text, size_hint_y=None, height=dp(height),
                   background_normal="", background_color=PANEL, color=TEXT)
        b.bind(on_release=lambda *_: callback())
        return b


class SetupScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        root = self.shell("Meet Heroku", "Your offline mobile phone houseboy")
        root.add_widget(make_label(
            "Heroku is designed to chat privately on your phone and help with everyday phone tasks.\n\n"
            "Before opening chat, review and approve the model download. The verified model package "
            "will be added after the ARMv7 runtime compatibility test. This starter build does not "
            "download a model yet and will clearly show when AI is unavailable.", 15))
        root.add_widget(make_label("Model: lightweight offline model (pending verified package)", 13, MUTED))
        root.add_widget(self.btn("I understand — continue to Heroku", self.approve))
        root.add_widget(self.btn("Not now — exit setup", App.get_running_app().stop))
        root.add_widget(make_label("Developed by Elias Sande", 12, MUTED))
        self.add_widget(root)

    def approve(self):
        app = App.get_running_app()
        app.store.set("model_download_approved", "1")
        app.manager.current = "chat"


class ChatScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        app = App.get_running_app()
        root = self.shell(app.store.get("assistant_name", "Heroku"), "Friendly chat • local history")
        self.log = TextInput(readonly=True, multiline=True, background_color=BG,
                             foreground_color=TEXT, cursor_color=ACCENT, font_size=dp(14),
                             padding=dp(10))
        for role, body in app.store.history():
            self.log.text += ("You: " if role == "user" else "Heroku: ") + body + "\n\n"
        root.add_widget(self.log)
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        self.entry = TextInput(hint_text="Talk to Heroku…", multiline=False,
                               background_color=PANEL, foreground_color=TEXT,
                               cursor_color=ACCENT, padding=dp(10))
        self.entry.bind(on_text_validate=lambda *_: self.send())
        row.add_widget(self.entry)
        row.add_widget(self.btn("Send", self.send, 52))
        root.add_widget(row)
        nav = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        nav.add_widget(self.btn("Phone", lambda: setattr(app.manager, "current", "phone"), 44))
        nav.add_widget(self.btn("Settings", lambda: setattr(app.manager, "current", "settings"), 44))
        root.add_widget(nav)
        self.add_widget(root)

    def send(self):
        text = self.entry.text.strip()
        if not text:
            return
        app = App.get_running_app()
        app.store.add_message("user", text)
        self.log.text += "You: " + text + "\n\n"
        self.entry.text = ""
        # Honest starter fallback. The local model adapter will replace this.
        reply = ("I'm here with you 😊 The offline language model is not installed in this starter build yet. "
                 "I can still show the phone dashboard and help you navigate the app.")
        app.store.add_message("assistant", reply)
        self.log.text += "Heroku: " + reply + "\n\n"
        self.log.cursor = (0, len(self.log.text))


class PhoneScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        app = App.get_running_app()
        root = self.shell("Phone overview", "Live values require Android system permissions")
        self.battery = make_label("Battery: checking…", 18)
        self.ram = make_label("Memory: checking…", 18)
        self.brightness = make_label("Brightness: Android bridge pending", 15, MUTED)
        root.add_widget(self.battery)
        root.add_widget(self.ram)
        root.add_widget(self.brightness)
        root.add_widget(make_label(
            "This screen is a safe scaffold. Native Android battery/RAM readings and brightness "
            "control will be wired through the Android bridge; no values are fabricated.", 13, MUTED))
        root.add_widget(self.btn("Refresh phone status", self.refresh))
        root.add_widget(self.btn("Back to chat", lambda: setattr(app.manager, "current", "chat")))
        root.add_widget(self.btn("Settings", lambda: setattr(app.manager, "current", "settings")))
        self.add_widget(root)
        self.refresh()

    def refresh(self):
        self.battery.text = "Battery: Android bridge not connected"
        self.ram.text = "Memory: Android bridge not connected"


class SettingsScreen(BaseScreen):
    def on_pre_enter(self, *_):
        self.clear_widgets()
        app = App.get_running_app()
        root = self.shell("Settings", "Make Heroku feel like your own")
        root.add_widget(make_label("Assistant name", 14, MUTED))
        self.name = TextInput(text=app.store.get("assistant_name", "Heroku"), multiline=False,
                              size_hint_y=None, height=dp(46), background_color=PANEL,
                              foreground_color=TEXT)
        root.add_widget(self.name)
        root.add_widget(make_label("Personality / instructions", 14, MUTED))
        self.personality = TextInput(text=app.store.get("personality", "Friendly, casual, helpful, and honest."),
                                     multiline=True, size_hint_y=None, height=dp(100),
                                     background_color=PANEL, foreground_color=TEXT)
        root.add_widget(self.personality)
        root.add_widget(self.btn("Save personalization", self.save))
        root.add_widget(make_label("Chat history is stored locally in Heroku's app data.", 13, MUTED))
        root.add_widget(self.btn("Clear chat history", self.clear_history))
        root.add_widget(self.btn("Files & app connections (planned)", lambda: app.notice("File/app access will use Android's picker and explicit permissions.")))
        root.add_widget(self.btn("Back to chat", lambda: setattr(app.manager, "current", "chat")))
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
        # Minimal non-blocking status feedback without additional UI dependencies.
        screen = self.manager.current_screen
        if hasattr(screen, "root_box"):
            screen.root_box.add_widget(make_label(message, 12, ACCENT, size_hint_y=None, height=dp(28)))


if __name__ == "__main__":
    HerokuApp().run()

"""Settings + chat history, stored as small JSON files."""
import json
import os
import time
import uuid

DEFAULTS = {
    'ai_name': 'heroku',
    'tone': 'Friendly',
    'custom': '',
    'max_tokens': 192,
    'ctx': 1024,
    'threads': 0,            # 0 = auto
    'unload_bg': False,
    'model_tier': '',
    'connected_apps': [],    # [{'label':..., 'package':...}]
}


def _write(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


class Store:
    def __init__(self, folder):
        self.folder = folder
        self.chat_dir = os.path.join(folder, 'chats')
        os.makedirs(self.chat_dir, exist_ok=True)
        self.settings_path = os.path.join(folder, 'settings.json')
        self.index_path = os.path.join(self.chat_dir, 'index.json')
        self.settings = dict(DEFAULTS)
        try:
            with open(self.settings_path, encoding='utf-8') as f:
                self.settings.update(json.load(f))
        except Exception:
            pass

    # -------- settings
    def get(self, key):
        return self.settings.get(key, DEFAULTS.get(key))

    def set(self, key, value):
        self.settings[key] = value
        _write(self.settings_path, self.settings)

    # -------- chats
    def _index(self):
        try:
            with open(self.index_path, encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def new_chat(self):
        now = time.time()
        return {'id': uuid.uuid4().hex[:12], 'title': 'New chat', 'created': now,
                'updated': now, 'messages': []}

    def save_chat(self, chat):
        chat['updated'] = time.time()
        _write(os.path.join(self.chat_dir, chat['id'] + '.json'), chat)
        idx = self._index()
        idx[chat['id']] = {'title': chat['title'], 'updated': chat['updated']}
        _write(self.index_path, idx)

    def load_chat(self, cid):
        try:
            with open(os.path.join(self.chat_dir, cid + '.json'), encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return None

    def list_chats(self):
        idx = self._index()
        rows = [{'id': k, 'title': v.get('title', 'Chat'), 'updated': v.get('updated', 0)}
                for k, v in idx.items()]
        rows.sort(key=lambda r: -r['updated'])
        return rows

    def last_chat_id(self):
        rows = self.list_chats()
        return rows[0]['id'] if rows else None

    def delete_chat(self, cid):
        try:
            os.remove(os.path.join(self.chat_dir, cid + '.json'))
        except OSError:
            pass
        idx = self._index()
        if idx.pop(cid, None) is not None:
            _write(self.index_path, idx)

    def clear_all(self):
        for r in self.list_chats():
            self.delete_chat(r['id'])

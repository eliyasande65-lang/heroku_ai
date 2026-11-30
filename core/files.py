"""Connected text files: stored locally, searched by keyword when the user asks something."""
import os
import re

TOKEN = re.compile(r'\w{3,}')
MAX_TOTAL = 800000


def looks_like_text(text):
    if not text.strip():
        return False
    sample = text[:4000]
    bad = sum(1 for ch in sample if ch == '\x00' or (ord(ch) < 9) or ch == '\ufffd')
    return bad / max(len(sample), 1) < 0.02


def _chunks(text, size=500):
    out, cur = [], ''
    for line in text.splitlines():
        if len(cur) + len(line) + 1 > size and cur:
            out.append(cur.strip())
            cur = ''
        while len(line) > size:
            out.append(line[:size])
            line = line[size:]
        cur += line + '\n'
    if cur.strip():
        out.append(cur.strip())
    return out


class FileIndex:
    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self._cache = {}

    def _safe(self, name):
        name = re.sub(r'[^\w.\- ]', '_', name).strip() or 'file.txt'
        return name[:80]

    def list(self):
        out = []
        for n in sorted(os.listdir(self.folder)):
            p = os.path.join(self.folder, n)
            if os.path.isfile(p):
                out.append((n, os.path.getsize(p)))
        return out

    def total_size(self):
        return sum(s for _, s in self.list())

    def add(self, name, text):
        """Returns (ok, message)."""
        name = self._safe(name)
        if not looks_like_text(text):
            return False, '%s does not look like a plain text file.' % name
        if self.total_size() + len(text) > MAX_TOTAL:
            return False, 'Too much file data connected already. Remove a file first.'
        with open(os.path.join(self.folder, name), 'w', encoding='utf-8') as f:
            f.write(text)
        self._cache.pop(name, None)
        return True, 'Connected %s.' % name

    def remove(self, name):
        try:
            os.remove(os.path.join(self.folder, name))
        except OSError:
            pass
        self._cache.pop(name, None)

    def _load(self, name):
        p = os.path.join(self.folder, name)
        m = os.path.getmtime(p)
        c = self._cache.get(name)
        if c and c[0] == m:
            return c[1]
        with open(p, encoding='utf-8', errors='ignore') as f:
            chunks = [(ch, set(TOKEN.findall(ch.lower()))) for ch in _chunks(f.read())]
        self._cache[name] = (m, chunks)
        return chunks

    def relevant_snippets(self, query, k=2, max_chars=650):
        q = set(TOKEN.findall(query.lower()))
        if not q:
            return []
        scored = []
        for name, _ in self.list():
            for ch, toks in self._load(name):
                s = len(q & toks)
                if s >= 2 or (len(q) <= 2 and s >= 1):
                    scored.append((s, name, ch))
        scored.sort(key=lambda x: -x[0])
        out, used = [], 0
        for s, name, ch in scored[:k]:
            piece = '[%s] %s' % (name, ch)
            if used + len(piece) > max_chars:
                piece = piece[:max(0, max_chars - used)]
            if piece:
                out.append(piece)
                used += len(piece)
        return out

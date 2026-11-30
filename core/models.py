"""Model tiers, recommendation, and a resumable downloader."""
import os
import ssl
import threading
import time
import urllib.error
import urllib.request

HF_BART = 'https://huggingface.co/bartowski/%s/resolve/main/%s'

TIERS = [
    {
        'key': 'turbo', 'name': 'Turbo', 'model': 'SmolLM2 135M', 'size_label': '~92 MB',
        'desc': 'Fastest replies, simpler conversation. Best for 1-2 GB RAM phones.',
        'filename': 'smollm2-135m-instruct-q4_0.gguf', 'min_bytes': 60 * 1024 * 1024,
        'urls': [HF_BART % ('SmolLM2-135M-Instruct-GGUF', 'SmolLM2-135M-Instruct-Q4_0.gguf'),
                 HF_BART % ('SmolLM2-135M-Instruct-GGUF', 'SmolLM2-135M-Instruct-Q4_K_M.gguf')],
    },
    {
        'key': 'balanced', 'name': 'Balanced', 'model': 'SmolLM2 360M', 'size_label': '~230 MB',
        'desc': 'Best speed and quality trade-off for most 32-bit phones.',
        'filename': 'smollm2-360m-instruct-q4_0.gguf', 'min_bytes': 150 * 1024 * 1024,
        'urls': [HF_BART % ('SmolLM2-360M-Instruct-GGUF', 'SmolLM2-360M-Instruct-Q4_0.gguf'),
                 HF_BART % ('SmolLM2-360M-Instruct-GGUF', 'SmolLM2-360M-Instruct-Q4_K_M.gguf')],
    },
    {
        'key': 'smart', 'name': 'Smart', 'model': 'Qwen2.5 0.5B', 'size_label': '~350-400 MB',
        'desc': 'Better conversation, slower. Wants 3 GB+ RAM.',
        'filename': 'qwen2.5-0.5b-instruct-q4_0.gguf', 'min_bytes': 250 * 1024 * 1024,
        'urls': ['https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_0.gguf',
                 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf'],
    },
]


def tier_by_key(key):
    for t in TIERS:
        if t['key'] == key:
            return t
    return None


def recommend_tier(total_ram_bytes):
    """Speed first: Balanced unless the phone is really tight on RAM."""
    gb = total_ram_bytes / (1024.0 ** 3) if total_ram_bytes else 2.0
    return tier_by_key('turbo' if gb < 1.6 else 'balanced')


def model_path(models_dir, tier):
    return os.path.join(models_dir, tier['filename'])


def find_installed(models_dir, preferred=''):
    """Return (tier, path) for the preferred (or first) fully downloaded model, else None."""
    order = []
    p = tier_by_key(preferred) if preferred else None
    if p:
        order.append(p)
    order += [t for t in TIERS if t is not p]
    for t in order:
        path = model_path(models_dir, t)
        try:
            if os.path.isfile(path) and os.path.getsize(path) >= t['min_bytes']:
                return t, path
        except OSError:
            pass
    return None


def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


class _NotFound(Exception):
    pass


class _Cancelled(Exception):
    pass


class Downloader(threading.Thread):
    """Resumable download. on_progress(done, total, bytes_per_sec); on_done(ok, info)."""

    def __init__(self, tier, models_dir, on_progress, on_done):
        super().__init__(daemon=True)
        self.tier, self.models_dir = tier, models_dir
        self.on_progress, self.on_done = on_progress, on_done
        self.cancel_flag = threading.Event()

    def cancel(self):
        self.cancel_flag.set()

    def run(self):
        os.makedirs(self.models_dir, exist_ok=True)
        final = model_path(self.models_dir, self.tier)
        last_err = 'download failed'
        for idx, url in enumerate(self.tier['urls']):
            part = '%s.%d.part' % (final, idx)
            try:
                self._fetch(url, part)
                os.replace(part, final)
                self.on_done(True, final)
                return
            except _Cancelled:
                self.on_done(False, 'Download cancelled. Tap download again to resume.')
                return
            except _NotFound as e:
                last_err = str(e)
                continue
            except Exception as e:  # network trouble: keep the .part so it can resume
                self.on_done(False, 'Network problem: %s. Tap download again to resume.' % e)
                return
        self.on_done(False, last_err)

    def _fetch(self, url, part, retry=True):
        done = os.path.getsize(part) if os.path.exists(part) else 0
        headers = {'User-Agent': 'Heroku/1.0'}
        if done:
            headers['Range'] = 'bytes=%d-' % done
        try:
            resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                          timeout=30, context=_ssl_context())
        except urllib.error.HTTPError as e:
            if e.code == 416 and retry:
                os.remove(part)
                return self._fetch(url, part, retry=False)
            if e.code in (401, 403, 404):
                raise _NotFound('Model file not found (HTTP %d).' % e.code)
            raise
        status = getattr(resp, 'status', 200)
        if done and status != 206:
            done = 0  # server ignored Range: start over
        total = 0
        cr = resp.headers.get('Content-Range')
        if cr and '/' in cr:
            try:
                total = int(cr.rsplit('/', 1)[1])
            except ValueError:
                total = 0
        if not total:
            try:
                total = int(resp.headers.get('Content-Length', 0)) + done
            except ValueError:
                total = 0
        t0, last_report, got_this_run = time.time(), 0.0, 0
        with open(part, 'ab' if done else 'wb') as f, resp:
            while True:
                if self.cancel_flag.is_set():
                    raise _Cancelled()
                chunk = resp.read(64 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                got_this_run += len(chunk)
                now = time.time()
                if now - last_report > 0.3:
                    last_report = now
                    self.on_progress(done, total, got_this_run / max(now - t0, 0.001))
        self.on_progress(done, total or done, 0)
        if done < self.tier['min_bytes']:
            raise _NotFound('Downloaded file looks too small (%d bytes).' % done)

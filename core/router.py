"""Instant answers (no model call) for short phone commands. Anything else returns None
and goes to the AI. Longer / troubleshooting-style messages always go to the AI."""
import re

from . import persona, sysinfo

WORD = re.compile(r"[a-z0-9']+")
# If any of these appear, the person wants advice, so the AI should answer.
TROUBLE = {'why', 'fix', 'drain', 'draining', 'drains', 'slow', 'slowly', 'problem', 'issue',
           'issues', 'help', 'improve', 'save', 'saver', 'last', 'lasts', 'long', 'tips', 'tip',
           'better', 'overheating', 'hot', 'bad', 'died', 'dies', 'dead', 'heat', 'heating',
           'clear', 'clean', 'explain', 'should', 'could', 'would', 'cannot', "can't", 'not',
           "doesn't", "isn't", 'wrong', 'stuck', 'freezes', 'freezing', 'lag', 'laggy'}


def _words(t):
    return WORD.findall(t)


def _gb(n):
    return sysinfo.fmt_bytes(n)


def _battery_reply():
    b = sysinfo.battery()
    if not b['ok']:
        return "I couldn't read the battery on this device."
    return 'Battery is at %d%% (%s, %.0f°C). %s' % (b['level'], b['status'].lower(), b['temp'],
                                                  sysinfo.battery_guidance(b))


def _ram_reply():
    r = sysinfo.ram()
    if not r['total']:
        return "I couldn't read the RAM numbers on this device."
    return 'RAM: %s free of %s (%d%% used). %s' % (_gb(r['avail']), _gb(r['total']),
                                                   r['pct_used'], sysinfo.ram_guidance(r))


def _storage_reply():
    s = sysinfo.storage()
    if not s['total']:
        return "I couldn't read the storage numbers."
    return 'Storage: %s free of %s (%d%% used).' % (_gb(s['free']), _gb(s['total']), s['pct_used'])


def _status_reply():
    return '\n'.join([_battery_reply(), _ram_reply(), _storage_reply(),
                      'Brightness: %d%%.' % sysinfo.get_brightness()])


def _brightness_reply(t, words):
    cur = sysinfo.get_brightness()
    m = re.search(r'(\d{1,3})', t)
    ws = set(words)
    if m:
        target = int(m.group(1))
    elif ws & {'max', 'maximum', 'full', 'highest'}:
        target = 100
    elif ws & {'min', 'minimum', 'lowest'}:
        target = 5
    elif ws & {'up', 'higher', 'brighter', 'brighten', 'increase'}:
        target = cur + 20
    elif ws & {'down', 'lower', 'dim', 'dimmer', 'reduce', 'decrease'}:
        target = cur - 20
    else:
        return 'Brightness is at %d%%.' % cur
    return sysinfo.set_brightness(target)[1]


def _find_app(query, apps):
    q = query.strip().lower()
    if not q:
        return None
    for a in apps:
        if a['label'].lower() == q:
            return a
    for a in apps:
        if a['label'].lower().startswith(q):
            return a
    for a in apps:
        if q in a['label'].lower():
            return a
    return None


def handle(text, ctx):
    """ctx = {'name': str, 'apps': [{'label','package'}]}. Returns reply text or None."""
    t = text.strip().lower()
    if not t:
        return None
    words = _words(t)
    n = len(words)
    ws = set(words)
    name = ctx.get('name') or 'heroku'
    bare = t.strip(' ?!.')

    # identity (answered by code so a tiny model can never get it wrong)
    if (re.search(r'\bwho\b.*\b(made|make|created|create|built|build|developed|develop|programmed|'
                  r'designed|coded|wrote|trained|owns)\b.*\b(you|u)\b', t)
            or re.search(r'\byour (creator|developer|maker|author|programmer|owner|inventor)\b', t)
            or re.search(r"\bwho('s| is) your (dad|father|boss|creator|developer|maker)\b", t)):
        return persona.identity_reply(name)
    if re.search(r'\bwho is elias( sande)?\b', t):
        return 'Elias Sande is the developer who built me.'
    if bare in ("what's your name", 'what is your name', 'who are you', 'what are you',
                'what should i call you', 'your name', 'introduce yourself'):
        return persona.identity_reply(name)
    if bare in ('help', 'commands', 'what can you do', 'what can you do for me'):
        return ('Try: "battery", "ram", "storage", "phone status", "brightness 40", '
                '"brightness up", or "open <app>" for apps you connected in Settings. '
                'Or just chat with me about anything.')

    # open an app (only short, command-like messages)
    m = re.match(r"^(?:please )?(?:open|launch|start)\s+(?:the\s+)?(?:app\s+)?([a-z0-9 .&'-]{1,30})$", bare)
    if m and n <= 4:
        target = m.group(1).strip()
        app = _find_app(target, ctx.get('apps') or [])
        if app:
            ok = sysinfo.launch_app(app['package'])
            return ('Opening %s…' % app['label']) if ok else ("I couldn't open %s." % app['label'])
        installed = _find_app(target, [{'label': l, 'package': p} for l, p in sysinfo.list_apps()])
        if installed:
            return ('I found %s, but it is not connected yet. Switch it on in Settings > '
                    'Connected apps and I can open it.' % installed['label'])
        return None

    # everything below: short, command-like messages without trouble words
    if n > 7 or (ws & TROUBLE) or 'free up' in t or 'clear up' in t:
        return None
    if ws & {'brightness', 'brighten', 'dim', 'dimmer'}:
        return _brightness_reply(t, words)
    if ws & {'status', 'overview', 'summary', 'report'} and (n <= 4 or 'phone' in ws):
        return _status_reply()
    if re.search(r'\bhow is my phone\b|\bhow\'s my phone\b', t):
        return _status_reply()
    if ws & {'battery', 'charge', 'charging', 'power'}:
        return _battery_reply()
    if 'ram' in ws or ('memory' in ws and not ws & {'storage', 'full', 'space'}):
        return _ram_reply()
    if ws & {'storage', 'space', 'disk'}:
        return _storage_reply()
    return None

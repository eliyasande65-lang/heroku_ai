"""Phone state: battery, RAM, storage, brightness, installed apps."""
import os
import platform

from .android_bridge import ON_ANDROID, activity

GB = 1024.0 ** 3
MB = 1024.0 ** 2


def fmt_bytes(n):
    if n >= GB:
        return '%.1f GB' % (n / GB)
    return '%d MB' % int(n / MB)


# ---------------------------------------------------------------- RAM
def _meminfo():
    info = {}
    try:
        with open('/proc/meminfo') as f:
            for line in f:
                k, _, v = line.partition(':')
                parts = v.split()
                if parts:
                    info[k.strip()] = int(parts[0])  # kB
    except Exception:
        pass
    return info


def ram():
    m = _meminfo()
    total = m.get('MemTotal', 0) * 1024
    avail = m.get('MemAvailable', m.get('MemFree', 0) + m.get('Cached', 0)) * 1024
    used = max(total - avail, 0)
    pct = (used / total * 100.0) if total else 0.0
    return {'total': total, 'avail': avail, 'used': used, 'pct_used': pct}


def ram_guidance(r):
    pct = r['pct_used']
    if not r['total']:
        return "I couldn't read the RAM numbers on this device."
    if pct >= 90:
        return ("RAM is almost full. Close apps you aren't using (swipe them out of Recents), "
                "and restart the phone if it still feels slow.")
    if pct >= 75:
        return "RAM is getting busy. Closing a few background apps will make things snappier."
    if pct >= 50:
        return "RAM use is normal. Nothing to worry about."
    return "RAM is nice and free."


# ---------------------------------------------------------------- storage
def storage():
    for path in ('/data', os.path.expanduser('~'), '/'):
        try:
            st = os.statvfs(path)
            total = st.f_blocks * st.f_frsize
            free = st.f_bavail * st.f_frsize
            used = max(total - free, 0)
            return {'total': total, 'free': free, 'used': used,
                    'pct_used': (used / total * 100.0) if total else 0.0}
        except Exception:
            continue
    return {'total': 0, 'free': 0, 'used': 0, 'pct_used': 0.0}


# ---------------------------------------------------------------- battery
_STATUS = {1: 'Unknown', 2: 'Charging', 3: 'Discharging', 4: 'Not charging', 5: 'Full'}


def battery():
    if not ON_ANDROID:
        return {'level': 80, 'charging': False, 'status': 'Discharging', 'temp': 31.0, 'ok': False}
    try:
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        IntentFilter = autoclass('android.content.IntentFilter')
        BM = autoclass('android.os.BatteryManager')
        it = activity().registerReceiver(None, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        level = it.getIntExtra(BM.EXTRA_LEVEL, -1)
        scale = it.getIntExtra(BM.EXTRA_SCALE, -1)
        status = it.getIntExtra(BM.EXTRA_STATUS, 1)
        temp = it.getIntExtra(BM.EXTRA_TEMPERATURE, 0) / 10.0
        pct = int(round(level * 100.0 / scale)) if level >= 0 and scale > 0 else -1
        return {'level': pct, 'charging': status in (2, 5), 'status': _STATUS.get(status, 'Unknown'),
                'temp': temp, 'ok': pct >= 0}
    except Exception:
        return {'level': -1, 'charging': False, 'status': 'Unknown', 'temp': 0.0, 'ok': False}


def battery_guidance(b):
    if not b['ok']:
        return "I couldn't read the battery on this device."
    if b['temp'] >= 42:
        return "The battery is hot. Take the case off, stay out of the sun, and pause heavy apps."
    if b['level'] <= 15 and not b['charging']:
        return "Battery is low. Plug in soon, lower the brightness, and turn on battery saver."
    if b['charging'] and b['level'] >= 95:
        return "Almost full. Unplugging around 80-90% is gentler on the battery."
    return "Battery looks fine."


# ---------------------------------------------------------------- brightness
_demo_brightness = [60]


def can_write_settings():
    if not ON_ANDROID:
        return True
    try:
        from jnius import autoclass
        return bool(autoclass('android.provider.Settings$System').canWrite(activity()))
    except Exception:
        return False


def get_brightness():
    """Returns 0-100."""
    if not ON_ANDROID:
        return _demo_brightness[0]
    try:
        from jnius import autoclass
        S = autoclass('android.provider.Settings$System')
        v = S.getInt(activity().getContentResolver(), S.SCREEN_BRIGHTNESS, 128)
        return int(round(v * 100.0 / 255.0))
    except Exception:
        return 50


def set_brightness(pct):
    """Returns (ok, message)."""
    pct = max(1, min(100, int(pct)))
    if not ON_ANDROID:
        _demo_brightness[0] = pct
        return True, 'Brightness set to %d%%.' % pct
    if not can_write_settings():
        return False, ("I need permission to change brightness. Open the Home tab and tap "
                       "'Allow brightness control'.")
    try:
        from jnius import autoclass
        S = autoclass('android.provider.Settings$System')
        cr = activity().getContentResolver()
        S.putInt(cr, S.SCREEN_BRIGHTNESS_MODE, S.SCREEN_BRIGHTNESS_MODE_MANUAL)
        S.putInt(cr, S.SCREEN_BRIGHTNESS, int(round(pct * 255.0 / 100.0)))
        return True, 'Brightness set to %d%%.' % pct
    except Exception as e:
        return False, 'Could not change brightness: %s' % e


def open_write_settings():
    if not ON_ANDROID:
        return
    from jnius import autoclass
    Intent = autoclass('android.content.Intent')
    Settings = autoclass('android.provider.Settings')
    Uri = autoclass('android.net.Uri')
    act = activity()
    intent = Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS)
    intent.setData(Uri.parse('package:' + act.getPackageName()))
    act.startActivity(intent)


# ---------------------------------------------------------------- apps
_DEMO_APPS = [('Calculator', 'demo.calc'), ('Camera', 'demo.camera'), ('Clock', 'demo.clock'),
              ('Files', 'demo.files'), ('Settings', 'demo.settings')]


def list_apps():
    """[(label, package)] of launchable apps, sorted by label."""
    if not ON_ANDROID:
        return list(_DEMO_APPS)
    try:
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        pm = activity().getPackageManager()
        main = Intent(Intent.ACTION_MAIN)
        main.addCategory(Intent.CATEGORY_LAUNCHER)
        infos = pm.queryIntentActivities(main, 0)
        seen, out = set(), []
        for i in range(infos.size()):
            ri = infos.get(i)
            pkg = str(ri.activityInfo.packageName)
            if pkg in seen:
                continue
            seen.add(pkg)
            out.append((str(ri.loadLabel(pm).toString()), pkg))
        out.sort(key=lambda x: x[0].lower())
        return out
    except Exception:
        return []


def launch_app(package):
    if not ON_ANDROID:
        return True
    try:
        act = activity()
        intent = act.getPackageManager().getLaunchIntentForPackage(package)
        if intent is None:
            return False
        act.startActivity(intent)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- summaries
def snapshot_text():
    """One compact line for the AI's system prompt."""
    b, r, s = battery(), ram(), storage()
    parts = []
    if b['ok']:
        parts.append('battery %d%% (%s, %.0fC)' % (b['level'], b['status'].lower(), b['temp']))
    if r['total']:
        parts.append('RAM %s free of %s (%d%% used)' % (fmt_bytes(r['avail']), fmt_bytes(r['total']),
                                                        r['pct_used']))
    if s['total']:
        parts.append('storage %s free of %s' % (fmt_bytes(s['free']), fmt_bytes(s['total'])))
    parts.append('brightness %d%%' % get_brightness())
    return '; '.join(parts)


def device_line():
    return '%s, %d cores' % (platform.machine() or '?', os.cpu_count() or 1)

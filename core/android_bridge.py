"""Thin wrappers around pyjnius so the rest of the app never touches Java directly.
Everything degrades gracefully on desktop (for quick testing)."""
import os

ON_ANDROID = 'ANDROID_ARGUMENT' in os.environ or 'ANDROID_STORAGE' in os.environ

REQ_PICK = 7311
MAX_FILE_CHARS = 300000


def activity():
    from jnius import autoclass
    return autoclass('org.kivy.android.PythonActivity').mActivity


def native_lib_dir():
    """Folder where Android unpacks lib*.so files. Only here may we execute our engine."""
    if not ON_ANDROID:
        return ''
    try:
        return str(activity().getApplicationInfo().nativeLibraryDir)
    except Exception:
        return ''


def supported_abis():
    if not ON_ANDROID:
        return []
    try:
        from jnius import autoclass
        Build = autoclass('android.os.Build')
        return [str(a) for a in Build.SUPPORTED_ABIS]
    except Exception:
        return []


def _display_name(cr, uri):
    try:
        from jnius import autoclass
        cols = autoclass('android.provider.OpenableColumns')
        cur = cr.query(uri, None, None, None, None)
        if cur is not None:
            try:
                if cur.moveToFirst():
                    idx = cur.getColumnIndex(cols.DISPLAY_NAME)
                    if idx >= 0:
                        return str(cur.getString(idx))
            finally:
                cur.close()
    except Exception:
        pass
    try:
        return str(uri.getLastPathSegment())
    except Exception:
        return 'file.txt'


def _read_uri(uri):
    from jnius import autoclass
    cr = activity().getContentResolver()
    name = _display_name(cr, uri)
    stream = cr.openInputStream(uri)
    ISR = autoclass('java.io.InputStreamReader')
    BR = autoclass('java.io.BufferedReader')
    reader = BR(ISR(stream, 'UTF-8'))
    lines, size = [], 0
    try:
        while True:
            line = reader.readLine()
            if line is None:
                break
            line = str(line)
            lines.append(line)
            size += len(line) + 1
            if size > MAX_FILE_CHARS:
                break
    finally:
        reader.close()
    return name, '\n'.join(lines)


def pick_text_files(callback):
    """Open the system file picker. callback([(name, text), ...]) runs on the Kivy thread."""
    from kivy.clock import Clock
    if not ON_ANDROID:
        Clock.schedule_once(lambda dt: callback([]), 0)
        return False
    from android import activity as aact
    from jnius import autoclass
    Intent = autoclass('android.content.Intent')
    intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
    intent.addCategory(Intent.CATEGORY_OPENABLE)
    intent.setType('*/*')
    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, True)

    def on_result(request, result, data):
        if request != REQ_PICK:
            return
        try:
            aact.unbind(on_activity_result=on_result)
        except Exception:
            pass
        out = []
        try:
            if result == -1 and data is not None:  # RESULT_OK
                uris = []
                clip = data.getClipData()
                if clip is not None:
                    for i in range(clip.getItemCount()):
                        uris.append(clip.getItemAt(i).getUri())
                else:
                    u = data.getData()
                    if u is not None:
                        uris.append(u)
                for u in uris:
                    try:
                        out.append(_read_uri(u))
                    except Exception:
                        pass
        finally:
            Clock.schedule_once(lambda dt: callback(out), 0)

    aact.bind(on_activity_result=on_result)
    activity().startActivityForResult(intent, REQ_PICK)
    return True

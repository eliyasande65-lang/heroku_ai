"""Builds the system prompt and trims history to fit the model's context."""
CREATOR = 'Elias Sande'

TONES = {
    'Friendly': 'warm, friendly and a little playful',
    'Professional': 'polite, clear and professional',
    'Playful': 'cheerful and witty, with light humour and the occasional emoji',
    'Brief': 'extremely concise, one or two short sentences',
}


def identity_reply(name):
    return ("I'm %s, a phone assistant developed by %s. I keep an eye on your battery, RAM and "
            "brightness, help troubleshoot, and I'm happy to chat about anything." % (name, CREATOR))


def system_prompt(settings, snapshot, app_labels, snippets):
    name = settings.get('ai_name') or 'heroku'
    tone = TONES.get(settings.get('tone'), TONES['Friendly'])
    parts = [
        'You are %s, a fast, friendly phone assistant (a "houseboy") living on the user\'s Android phone. '
        'You were developed by %s. Your style is %s. '
        'Keep answers short (1-4 sentences) unless asked for more. '
        'Chat about anything the user wants and keep the conversation going. '
        'Help troubleshoot the phone when asked. If you do not know something, say so. '
        'Never claim you performed an action you did not perform.' % (name, CREATOR, tone),
        'Phone right now: %s.' % snapshot,
    ]
    if app_labels:
        parts.append('Apps the user connected (you can open them if asked): %s.' % ', '.join(app_labels[:12]))
    if snippets:
        parts.append('Notes from the user\'s files:\n' + '\n'.join(snippets))
    custom = (settings.get('custom') or '').strip()
    if custom:
        parts.append('Extra instructions from the user: %s' % custom[:400])
    return '\n'.join(parts)


def build_messages(system, history, ctx, max_tokens):
    """System + as many recent messages as fit (about 3.3 chars per token, on purpose pessimistic)."""
    budget = max(400, int((ctx - max_tokens - 80) * 3.3) - len(system))
    picked, used = [], 0
    for m in reversed(history):
        c = len(m['content'])
        if used + c > budget and picked:
            break
        picked.append({'role': m['role'], 'content': m['content'][-budget:]})
        used += min(c, budget)
    picked.reverse()
    return [{'role': 'system', 'content': system}] + picked

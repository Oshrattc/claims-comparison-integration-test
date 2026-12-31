"""The component that talks to the extension, and the strict check of what it returns. Everything is kept per session."""
import re
import secrets
from pathlib import Path

import streamlit.components.v1 as components

COLUMNS = ('IL claim', 'IL refers to', 'Closest EP claim', 'EP refers to', 'Relation', 'Decisive difference')
STATUSES = ('complete', 'withheld', 'failed', 'stopped', 'interrupted')
TIMES = ('preparation', 'upload', 'answer', 'total')
# What the invented documents say. w = housing waterproof to 2.5 m, m = magnetic base, s = brightness sensor, c = colour temperature,
# r = remote control: (refers to, what the claim requires beyond a plain lamp, with everything inherited)
_IL = {'IL 1': ('none', set()), 'IL 2': ('IL 1', set('w')), 'IL 3': ('IL 2', set('wm')), 'IL 4': ('IL 1', set('s')), 'IL 5': ('IL 4', set('sc'))}
_EP = {'EP 1': ('none', set()), 'EP 2': ('EP 1', set('s')), 'EP 3': ('EP 1', set('w')), 'EP 4': ('EP 1', set('m')), 'EP 5': ('EP 2', set('scr'))}
_CLAIMS = {**_IL, **_EP}
_OPTIONAL = {'IL 5': set('r'), 'EP 3': set('m')}

# How a difference may be written. Each feature with its own measures, and each other word, becomes one sign; everything else is refused.
_RANGE = r'2700 ?k? ?(?:to|and|-|–|—) ?3000 ?k\b'
_LUX = r'below 10 ?(?:±|\+/-) ?2 ?lux\b'
_FEATURES = {
    'w': r'(?:(?:lamp )?housing (?:(?:that |which )?(?:is |must be |to be |be |being )?))?\b(?:waterproof(?:ing|ness)?|water[ -]proof)\b(?: (?:the )?(?:lamp )?housing\b)?(?:,? \(?(?:(?:to|at|with|for|of) )?(?:(?:a|the) )?(?:minimum )?(?:depth )?(?:of )?(?:at least )?2\.5 ?(?:m|met(?:re|er)s?)\b\)?)?|\bdepth of (?:at least )?2\.5 ?(?:m|met(?:re|er)s?)\b',
    'm': r'\bmagnetic (?:lamp )?base\b(?:,? \(?(?:(?:with|having|and|of|providing) )?(?:(?:a|the|its) )?(?:(?:minimum )?(?:magnetic )?holding (?:force|strength) )?(?:of )?(?:at least |a minimum of |minimum )?15 ?n(?:ewtons?)?\b\)?)?|\bholding force of (?:at least )?15 ?n(?:ewtons?)?\b',
    's': r'\b(?:ambient )?(?:light |brightness )?sensor\b(?: (?:that|which|to|for|and) (?:automatically )?(?:switch(?:es|ing)?|turn(?:s|ing)?)\b(?: on\b)?(?: (?:the )?(?:light source|light|lamp)\b)?(?: on\b)?)?(?: \(?(?:(?:when|if|at|once) )?(?:the )?(?:ambient )?(?:(?:light|brightness)(?: level)? )?(?:(?:is|falls|drops) )?' + _LUX + r'\)?)?|\bswitch(?:es)? (?:on )?(?:the light(?: source)? on )?(?:when the ambient light is )?' + _LUX,
    'c': r'(?:\blight source (?:that |which )?)?(?:\bemit(?:s|ting|ted)? )?(?:\blight )?(?:\b(?:at|with|of|having|in) )?(?:\b(?:a|the) )?\bcolou?r temperature\b(?: range\b)?(?: \(?(?:(?:of|from|between|in the range of) )?' + _RANGE + r'\)?)?|\bemit(?:s|ting|ted)? light (?:at|of|with|between) ' + _RANGE,
    'r': r'\bremote[ -]?control(?:ler)?\b'}
_SIGNS = {sign: set(words.split()) for sign, words in {
    '+': 'require requires required requiring requirement requirements mandatory mandate mandates mandated need needs needed demand demands demanded must comprise comprises comprised comprising include includes included including '
         'has have having contain contains contained containing recite recites recited specify specifies specified define defines defined state states stated add adds adding impose imposes inherit inherits inherited inheriting present with',
    '-': 'not no without lack lacks lacking absent missing omits', '?': 'optional optionally may', '!': 'only solely exclusively', 'A': 'additional additionally extra further furthermore more', 'n': 'mention mentions mentioned',
    '<': 'unlike than beyond', '@': 'in by for from of within under to via through on', '&': 'and', ';': 'whereas while but although though however yet that which where because since', 'B': 'both each',
    '': 'a an the its it this is are be being been as does do also merely just simply explicitly explicit specifically one makes leaves claim claims lamp feature features element limitation limitations technical'}.items()}
_SIGN_OF = {word: sign for sign, words in _SIGNS.items() for word in words}
_FIELDS = {'request_id', 'status', 'sent', 'mode_verified', 'times', 'warnings', 'codes', 'rows'}
_bridge = components.declare_component('assistant_bridge', path=str(Path(__file__).resolve().parent / 'component'))

MESSAGES = {
    'STOPPED': 'You stopped the test.',
    'NOT_SIGNED_IN': 'The assistant asks for a sign-in. Sign in there yourself, then run the test again.',
    'SIGN_IN_NEEDED': 'The assistant page did not open in time. Open it, sign in, then run the test again.',
    'SIGNED_OUT': 'You were signed out of the assistant during the test.',
    'CHATBOT_BUSY': 'The assistant is still working on another question. Wait until it has finished.',
    'PROMPT_NOT_EMPTY': 'The question box of the assistant already holds text. Empty it yourself, then run the test again.',
    'CONTROL_NOT_IDENTIFIED': 'A control of the assistant page was not found. You may be signed out, its side panel may be closed, or the page has changed.',
    'NEW_CONVERSATION_NOT_CONFIRMED': 'A new, empty conversation could not be confirmed.',
    'MODE_NOT_VERIFIED': 'The required reasoning mode could not be verified.',
    'MODE_NOT_SELECTED': 'The page gives contradictory signs of the reasoning mode.',
    'UPLOAD_REFUSED': 'The assistant did not accept the documents.',
    'ATTACHMENTS_NOT_CONFIRMED': 'The two documents were not both shown as attached.',
    'OTHER_ATTACHMENTS': 'The question had other attachments than the two test documents.',
    'NOT_READY_TO_SEND': 'The last check before sending failed.',
    'SENDING_NOT_CONFIRMED': 'The send button was pressed once, but no sign of processing followed.',
    'CHATBOT_ERROR': 'The assistant reported an error.',
    'NO_ANSWER': 'The assistant gave no answer.',
    'ANSWER_TIMEOUT': 'No finished answer within the time limit.',
    'ANSWER_NOT_MATCHED': 'The answer could not be shown to belong to this question.',
    'END_MARKER_MISSING': 'The answer is incomplete: its end marker is missing.',
    'END_MARKER_MISPLACED': 'The end marker is not where it should be.',
    'ROWS_DIFFER': 'The table does not have exactly the five expected rows.',
    'TABLE_INCOMPLETE': 'A row of the table is incomplete.',
    'SEVERAL_ANSWERS': 'More than one answer appeared.',
    'UNEXPECTED_CONTENT': 'The answer holds something that does not belong to this test.',
    'DEPENDENCY_DIFFERS': 'The answer gives a reference between claims that is not in the invented documents.',
    'COMPARISON_DIFFERS': 'The answer names a wrong closest claim or relation for the invented documents. It was withheld; it is in the extension window.',
    'PAGE_RELOADED': 'The assistant page was loaded anew during the test, or you were signed out.',
    'PAGE_CLOSED': 'The assistant page was closed or no longer answered.',
    'PAGE_NOT_ACCESSIBLE': 'Chrome did not allow the extension to work on the assistant page.',
    'FINISHED_BUTTONS_MISSING': 'The buttons of a finished answer were not detected; the test waited longer and used the other signs.',
    'INTRODUCTION_LEFT_OUT': 'The answer began with a short introduction, which stayed in your browser.',
    'MARKER_IN_TABLE': 'The end marker was in the last table row, which is accepted.',
    'PAGE_LOADED_ANEW': 'Opening a new conversation loaded the assistant page anew.',
    'PAGE_USED_BY_HAND': 'The assistant page was used by hand during the test, which may have influenced it.',
}


def _signs(low, il, ep):
    """The text as signs: I and E are the two claims of this row, B both, w m s c r features. None if anything is not understood.
    Also the earlier claims named as the source of a feature."""
    sources = []
    def claim(m):
        name = f'{m[1].upper()} {m[2]}' if m[2] else (il if m[1] == 'il' else ep)
        if name in (il, ep): return ' #I ' if name == il else ' #E '
        sources.append(name); return ' #P '
    def plain_claims(m): sources.append(tuple(n for n in m.groups() if n)); return ' #P '
    for sign, pattern in _FEATURES.items(): low = re.sub(pattern, f' #{sign} ', low)
    low = re.sub(r'\b(?:the |exactly )*same(?= +#[wmscr])', '', low)
    low = re.sub(r'\b(requires?|specif(?:y|ies)|states?|mandates?|demands?) that\b', r'\1', low)
    low = re.sub(r'\b(?:in contrast to|as opposed to|(?:as |when )?compared (?:to|with)|in comparison (?:to|with))\b', ' unlike ', low)
    low = re.sub(r'\bdoes(?= *(?:[;,.)]|$))', ' has ', low)
    low = re.sub(r'\b(?:claims? )?(il|ep)(?: claims?)?(?: ([1-5])\b(?!\.\d))?(?![\w])', claim, low)
    low = re.sub(r'\bclaims? ([1-5])\b(?!\.\d)(?: (?:and|or|to) ([1-5])\b(?!\.\d))?', plain_claims, low)
    low = re.sub(r'[;.()]| [-–—] ', ' ; ', low).replace(',', ' , ').replace(':', ' ')
    out = ''
    for word in low.split():
        if word[0] == '#': out += word[1:]
        elif word in ';,': out += word
        elif word in _SIGN_OF: out += _SIGN_OF[word]
        else: return None, sources
    return out, sources


def _statements(signs):
    """The single statements, each about one claim, both claims, or neither named."""
    signs = re.sub(r'[,;&]*;[,;&]*', ';', re.sub(r',+&?', ',', signs)).strip(',;')
    signs = re.sub(r'(?<=[wmscr])[,&](?=[wmscr])', '', signs)                       # a list of features
    signs = re.sub(r'(^|;)@?([IE]),(?=[wmscr])', r'\1\2', signs)                    # "In IL 5, a remote control ..."
    signs = re.sub(r'(^|;)<([IE]),([^;,&]*)', r'\1\3<\2', signs)                    # "Unlike IL 5, EP 5 ..."
    signs = re.sub(r'[,;]<', '<', signs)
    signs = re.sub(r'(?:I&E|E&I)B?|B(?:I&E|E&I)', 'B', signs)
    signs = re.sub(r'\+*(?:@P)(?:&@?P)*', '+P', signs).replace('@', '')
    signs = re.sub(r'(^|[;,&])\?([wmscr]+)([IE])\+([IE])(?=$|[;,&])', r'\1?\2\3;+\4', signs)   # "the optional x of IL 5 is mandatory in EP 5"
    signs = re.sub(r'(^|[;,&])([IE][^IEB;,&<]*[wmscr])([-?]\+*[IE])(?=$|[;,&])', r'\1\2;\3', signs)   # "EP 5 requires x not required by IL 5"
    signs = re.sub(r'(^|[;,&])([IE]-\+*[wmscr]+)([IE])(?=$|[;,&])', r'\1\2<\3', signs)   # "IL 5 lacks the x of EP 5"
    return [re.sub(r'\++', '+', s) for s in re.split('[;,&]', signs)]


def _difference_fits(text, il, ep):
    """Every statement must be understood and true for the invented claims, and one must name a real difference (or "none" if there is
    none). A claim to which a requirement is wrongly attributed, or two statements that contradict each other, are thus refused."""
    if not 0 < len(text) <= 400 or re.search(r"""[^A-Za-z0-9 .,;:()'"’“”/±≥=>+\-–—]""", text): return False
    low = re.sub(r"n['’]t\b", ' not', text.lower()); low = re.sub('≥|>=', ' at least ', low); low = ' '.join(re.sub('["“”]', '', low).split()).rstrip('.')
    own = {'I': _CLAIMS[il][1], 'E': _CLAIMS[ep][1]}; differing, shared = own['I'] ^ own['E'], own['I'] & own['E']; other = {'I': 'E', 'E': 'I'}; name = {'I': il, 'E': ep}
    if not differing:
        same = r'(?:identical|same|equivalent)(?: (?:technical )?(?:requirements?|scope|features?|limitations?|meaning' + ('|wording' if il in ('IL 1', 'IL 4') else '') + r'))?'
        pair = f'(?:{il.lower()} and {ep.lower()}|{ep.lower()} and {il.lower()}|them|(?:the |both )?(?:two )?claims)'
        begin = re.match(rf'(?:none|no (?:technical |decisive |substantive )*differences?(?: in (?:scope|requirements|(?:technical )?meaning))?(?: between {pair})?|{same})(?= *(?:[;:,.(]|$| [-–—] ))', low)
        if not begin: return False
        low = low[begin.end():]
        low = re.sub(rf'(?<=[;:,.(])\s*(?:the )?{same}(?= *(?:[;,.)]|$))|(?<=[;:,.(])\s*both(?: claims)? (?:are identical|(?:require|have|recite) (?:exactly )?the same(?: (?:requirements|features|housing|lamp))?)(?= *(?:[;,.)]|$))', '', low)
        if il[3] != ep[3]: low = re.sub(r'(?<=[;:,.(])\s*only (?:the )?claim (?:number|numbers|numbering) differs?(?= *(?:[;,.)]|$))', '', low)
        if not re.search('[a-z0-9]', low): return True
    else:
        for side, mine in (('IL', 'broader' if own['I'] < own['E'] else 'narrower'), ('EP', 'narrower' if own['I'] < own['E'] else 'broader')):
            a, b = (il, ep) if side == 'IL' else (ep, il)
            low = re.sub(rf'\b{a.lower()} is {mine}(?: than {b.lower()})?(?= *(?:[;:,.(]|$)| (?:because|since|as)\b)( as\b)?', ' ', low)
    signs, sources = _signs(low, il, ep)
    if signs is None: return False
    last_features, last_kind, named, said = set(), None, False, {'I': set(), 'E': set()}
    for s in _statements(signs):
        if not s: continue
        source = 'P' in s; s = re.sub(r'\++', '+', s.replace('P', ''))
        than = re.fullmatch(r'(.*)<([IE])', s); s = than[1] if than else s
        who, groups = re.findall('[IEB]', s), re.findall('[wmscr]+', s); features = set(groups[0]) if groups else last_features
        if re.search('[^IEBwmscr+?!An-]', s) or len(who) > 1 or len(groups) > 1 or any(s.count(c) > 1 for c in '-?!An') or s.count('+') > 2: return False
        if '?' in s: s = s.replace('!', '')
        if ('-' in s or '?' in s) and re.search('[!A]', s) or '-' in s and re.search('[?n]', s) or 'n' in s and '?' not in s: return False
        kind = 'lacks' if '-' in s else 'optional' if '?' in s else 'requires'
        if not features: return False
        if not who:   # no claim named: the difference itself, or "(mandatory)" after a statement
            if than or kind != 'requires' or '!' in s or 'n' in s or (not groups and last_kind != 'requires'): return False
            if groups:
                if not features <= differing: return False
                named = True
            sides = [k for k in 'IE' if features <= own[k]]
        else:
            if not groups and s in ('I', 'E', 'B'): return False
            sides = ['I', 'E'] if who[0] == 'B' else [who[0]]; alone = than is not None or 'A' in s
            if '!' in s:
                if re.search('![IE]', s) or re.fullmatch(r'[wmscr]+\+?[IE]!', s): alone = True
                elif not re.fullmatch(r'[IE]\+?!\+?[wmscr]+', s) or features != own[sides[0]]: return False   # "requires only ..."
            if len(sides) == 2 and (alone or kind == 'optional'): return False
            for k in sides:
                if not (features <= own[k] if kind == 'requires' else not features & own[k] if kind == 'lacks' else features <= _OPTIONAL.get(name[k], set())): return False
                if kind == 'requires': said[k] |= features
            if kind == 'optional' and groups and 'm' in features and re.search(r'holding|\b15\b', low): return False   # the optional base has no such measure
            if alone:
                k = other[sides[0]]
                if than and than[2] != k or not (features <= own[k] if kind != 'requires' else not features & own[k]): return False
            if len(sides) == 1 and features & differing: named = True
        if source:
            if kind != 'requires' or len(sides) != 1 or not _sources_fit(sources, name[sides[0]], features): return False
        last_features, last_kind = features, kind
    return not differing or named and said['I'] & shared == said['E'] & shared   # a shared requirement must not look like a difference


def _sources_fit(sources, claim, features):
    """The claims named as the source of a feature are earlier claims of the same chain, and one of them requires it."""
    chain = []
    while _CLAIMS[claim][0] != 'none': claim = _CLAIMS[claim][0]; chain.append(claim)
    named = [n for s in sources for n in ([s] if isinstance(s, str) else [f'{claim[:2]} {x}' for x in s])]
    return all(n in chain for n in named) and features <= set().union(*(_CLAIMS[n][1] for n in named))


def _row_fits(row):
    il, il_ref, ep, ep_ref, relation, text = row
    if il not in _IL or ep not in _EP or il_ref.lower() != _IL[il][0].lower() or ep_ref.lower() != _EP[ep][0].lower(): return False
    mine, theirs = _IL[il][1], _EP[ep][1]
    if len(mine ^ theirs) != min(len(mine ^ other) for _, other in _EP.values()): return False   # not a closest claim
    if relation != ('SAME' if mine == theirs else 'IL NARROWER' if mine > theirs else 'IL BROADER' if mine < theirs else 'OVERLAP'): return False
    return _difference_fits(text, il, ep)


def message(code): return MESSAGES.get(code, 'Another problem; the details are in the extension window.') + f' ({code})'


def valid(value):
    """The result without its request number, or None if anything in it is not exactly as agreed."""
    if not isinstance(value, dict) or set(value) != _FIELDS or value['status'] not in STATUSES: return None
    if type(value['sent']) is not bool or type(value['mode_verified']) is not bool: return None
    times, rows = value['times'], value['rows']
    if not isinstance(times, dict) or not set(times) <= set(TIMES) or any(type(t) not in (int, float) or not 0 <= t < 86400 for t in times.values()): return None
    for name in ('warnings', 'codes'):
        if not isinstance(value[name], list) or len(value[name]) > 20 or any(not isinstance(c, str) or not re.fullmatch('[A-Z_]{3,40}', c) for c in value[name]): return None
    if value['status'] == 'complete':
        if not (value['sent'] and value['mode_verified']) or value['codes'] or not isinstance(rows, list) or len(rows) != 5: return None
        for i, r in enumerate(rows, 1):
            if not isinstance(r, list) or len(r) != 6 or any(not isinstance(c, str) for c in r) or r[0] != f'IL {i}' or not _row_fits(r): return None
    elif rows != []: return None
    return {k: v for k, v in value.items() if k != 'request_id'}


def accept(state, value):
    """The result if it answers the present request of THIS session, else None. The request number is then replaced, so that a late,
    repeated or foreign value is never shown."""
    if not isinstance(value, dict) or value.get('request_id') != state.get('request_id'): return None
    state['request_id'] = secrets.token_hex(16)
    return valid(value) or {'status': 'refused'}


def bridge(state):
    state.setdefault('request_id', secrets.token_hex(16))
    return _bridge(request_id=state['request_id'], key='assistant', default=None)

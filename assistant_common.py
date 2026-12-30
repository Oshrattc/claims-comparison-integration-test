"""The component that talks to the extension, and the strict check of what it returns. Everything is kept per session."""
import re
import secrets
from pathlib import Path

import streamlit.components.v1 as components

COLUMNS = ('IL claim', 'IL refers to', 'Closest EP claim', 'EP refers to', 'Relation', 'Decisive difference')
STATUSES = ('complete', 'withheld', 'failed', 'stopped', 'interrupted')
TIMES = ('preparation', 'upload', 'answer', 'total')
# What the invented documents say: (refers to, what the claim requires beyond a plain lamp, with everything inherited)
_IL = {'IL 1': ('none', set()), 'IL 2': ('IL 1', {'waterproof'}), 'IL 3': ('IL 2', {'waterproof', 'magnetic'}), 'IL 4': ('IL 1', {'sensor'}), 'IL 5': ('IL 4', {'sensor', 'colour'})}
_EP = {'EP 1': ('none', set()), 'EP 2': ('EP 1', {'sensor'}), 'EP 3': ('EP 1', {'waterproof'}), 'EP 4': ('EP 1', {'magnetic'}), 'EP 5': ('EP 2', {'sensor', 'colour', 'remote'})}
_NAMED_BY = {'waterproof': ('waterproof', 'water proof', 'depth'), 'magnetic': ('magnetic', 'holding force'), 'sensor': ('brightness', 'sensor', 'ambient'), 'colour': ('colour temperature', 'color temperature', '2700'), 'remote': ('remote',)}
_WORDS = set((
    'a additional additionally adds added also an and any are as at base both brings but by claim claims comparison compared comprise comprises comprising contain contains covers defines demands dependency '
    'depends dependent difference differences different differ differs do does each element equal equivalent every explicit explicitly extra feature features for from further furthermore has have having '
    'here however identical imposes in include included includes including inherit inherited inheriting inherits instead is it its lack lacking lacks leaves limitation limitations limited limits makes '
    'mandates mandatory mention mentioned mentions merely missing more narrower broader must needs neither no non none nor not number numbering numbers of on only optional optionally or other otherwise '
    'present absent parent recite recited recites refer reference refers require required requirement requirements requires s same scope specified specifies specify states technical than that the their '
    'them there therefore these they this through thus to unlike via vs was where whereas wherein which while with within without wording yet portable lamp housing light source mounted rechargeable battery '
    'powers waterproof waterproofing water proof depth metre metres meter meters magnetic base holding force least minimum brightness sensor switch switches switching ambient below lux emits emitting '
    'emitted colour color temperature range between remote control controls il ep '
    'adding emit power powered mount mounting depend impose define cover limit mandate demand elements condition conditions force strength newton newtons kelvin threshold level value values specifically specific solely simply rather already whether while although though however still turn turns turning off automatically colder warmer narrow broad stricter subject matter invented document documents claimed inherently indirectly directly own above under up are been being can may not').split())
_CLAIM_NUMBERS = re.compile(r'\b(IL|EP|claims?)( claims?)? [1-5]\b((, | and | or | to )[1-5]\b)*(?!\.\d)', re.I)
_MEASURES = re.compile(r'\b2\.5 ?(m|met(re|er)s?)\b|\b15 ?N\b|\b10 ?(±|\+/-) ?2 ?(lux\b)?|\b2700 ?K?( ?(to|and|-|–|—) ?3000 ?K)\b|\b(2700|3000) ?K\b')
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


def _difference_fits(text, differing):
    """Only words, measures and claim numbers of this test, and it names a real difference or says that there is none."""
    if not 0 < len(text) <= 400 or re.search(r"""[^A-Za-z0-9 .,;:()'"’“”/%±≥≤=+\-–—]""", text): return False
    rest = _MEASURES.sub(' ', _CLAIM_NUMBERS.sub(' ', text)); low = text.lower()
    if re.search(r'\d', rest) or any(w.lower() not in _WORDS for w in re.findall('[A-Za-z]+', rest)): return False
    says_none = re.match(r'(none|no (technical )?differences?|identical|same)\b', low) is not None
    return not says_none and any(term in low for f in differing for term in _NAMED_BY[f]) if differing else says_none


def _row_fits(row):
    il, il_ref, ep, ep_ref, relation, text = row
    if il not in _IL or ep not in _EP or il_ref.lower() != _IL[il][0].lower() or ep_ref.lower() != _EP[ep][0].lower(): return False
    mine, theirs = _IL[il][1], _EP[ep][1]
    if len(mine ^ theirs) != min(len(mine ^ other) for _, other in _EP.values()): return False   # not a closest claim
    if relation != ('SAME' if mine == theirs else 'IL NARROWER' if mine > theirs else 'IL BROADER' if mine < theirs else 'OVERLAP'): return False
    return _difference_fits(text, mine ^ theirs)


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

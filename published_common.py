"""Published claims: check of the two inputs, the rule when a run may start, and the check of what comes back. Kept per session only.

The chosen document never reaches this server: the browser sends its SHA-256. The one accepted application number is recognised by its
SHA-256 as well. The result is checked for its FORM only. Whether a comparison is right is not judged here, and never claimed."""
import hashlib
import re
import secrets
from pathlib import Path

import streamlit.components.v1 as components

from assistant_common import MESSAGES
from auto_common import LOST, REFUSED

NUMBER_SHA256 = '369cc00a7ad8057c607318804f159da903a5f4f7026ecd92adc0b6ed76a1f315'
FOREIGN_SHA256 = '3d782a2d7a60b3157383d551405852fb89b5add6e91f457197b269ce74302ebb'
PDF_SHA256 = '1482676941fe6f30aed20a857fede309f4ef86fe2bf03c1b609c07d867413e69'
CLAIMS, FOREIGN_CLAIMS = int('33'), int('15')

_component = components.declare_component('correspondence_bridge', path=str(Path(__file__).resolve().parent / 'published_component'))
_HEX = re.compile('[0-9a-f]{32}')
STATUSES = ('complete', 'withheld', 'failed', 'stopped', 'interrupted')
TIMES = {'preparation': 'Preparation', 'upload': 'Document upload', 'first_text': 'First answer text after sending', 'answer': 'AI response', 'verification': 'Completion check', 'total': 'Total'}
_FIELDS = {'request_id', 'status', 'code', 'sent', 'mode_verified', 'documents_verified', 'foreign', 'times', 'warnings', 'codes', 'notes', 'faults', 'counts', 'definitions', 'rows'}
# No effect on the answer: listed under the technical details if the answer is structurally complete
HANDLED = {'PAGE_LOADED_ANEW', 'MARKER_IN_TABLE', 'INTRODUCTION_LEFT_OUT', 'FINISHED_BUTTONS_MISSING', 'RECORDS_ON_ONE_LINE', 'EXTRA_SEPARATORS', 'MARKER_NOT_ON_OWN_LINE', 'DEFINITIONS_KEPT', 'CODE_NOT_FIRST', 'MERGED_TABLE_CELLS'}
WORDS = {**MESSAGES,
         'NO_RECORDS': 'No claim records were found in the answer.', 'RECORDS_MISSING': 'Claims without a record.', 'RECORDS_DUPLICATED': 'Claims with more than one record.', 'ANSWER_RESTARTED': 'The answer started again.',
         'RECORD_UNFINISHED': 'A record is cut off.', 'RECORDS_GROUPED': 'Several claims were put into one record.', 'FIELD_MISSING': 'A required field is missing or empty.', 'INVALID_REFERENCE': 'A claim number is named that the document does not have.',
         'INVALID_RELATION': 'The scope code is not one of the agreed codes.', 'COUNTERPART_MISSING': 'Neither a counterpart nor "NONE" is stated.', 'DEPENDENCY_MISSING': 'The dependency of a dependent claim is not stated.',
         'CAPTURE_INCOMPLETE': 'The answer could not be read completely from the page.', 'RUN_NOT_VALID': 'The run could not be confirmed as valid.',
         'UNEXPECTED_CONTENT': 'The answer also holds text that belongs to no claim. It is not shown here; it is in the extension.', 'ALTERNATIVES_EMPTY': 'The last field was left empty in the answer.', 'NONE_WITHOUT_REASON': 'No counterpart is named, and no reason is given.',
         'DEPENDENCY_UNCLEAR': 'The stated dependency does not name the claim to which the document refers. Please check it.', 'RECORDS_NOT_IN_ORDER': 'The records were not in ascending order. They are shown as given.', 'PICTURE_IN_ANSWER': 'The answer holds a picture that cannot be read as text.',
         'RECORDS_ON_ONE_LINE': 'Several records stood in one paragraph and were separated at "IL number".', 'EXTRA_SEPARATORS': 'A last field held further separators; its text is kept whole.', 'MARKER_NOT_ON_OWN_LINE': 'The end marker was not on a line of its own.',
         'DEFINITIONS_KEPT': 'The answer defines abbreviations outside the records; they are shown above the table.', 'CODE_NOT_FIRST': 'The request identifier was not in the first line.', 'MERGED_TABLE_CELLS': 'The answer used merged table cells.'}


def message(code, claims=()): return WORDS.get(code, 'Another problem; the details are in the extension.') + (f' IL {", ".join(map(str, claims))}.' if claims else '') + f' ({code})'


# ---- the two inputs
def _sha(text): return hashlib.sha256(text.encode()).hexdigest()


def check_number(text):
    """(number or None, note)"""
    if not text.strip(): return None, None
    m = re.fullmatch(r'(?:IL ?)?([0-9]{6})', text.strip(), re.I | re.A)
    if not m: return None, {'ok': False, 'text': 'Not a valid application number: six digits are needed, with or without "IL" before them.'}
    if _sha('IL' + m[1]) != NUMBER_SHA256: return None, {'ok': False, 'text': 'This test accepts only the one application number chosen for it.'}
    return m[1], {'ok': True, 'text': 'Accepted.'}


def check_pdf(sha):
    """(SHA-256 or None, note)"""
    if not sha: return None, None
    if not re.fullmatch('[0-9a-f]{64}', sha): return None, {'ok': False, 'text': 'This is not a PDF file that can be used here. It stayed in your browser.'}
    if sha != PDF_SHA256: return None, {'ok': False, 'text': 'This is not the exact claims document chosen for this test. It stayed in your browser.'}
    return sha, {'ok': True, 'text': 'Accepted: exactly the claims document chosen for this test.'}


# ---- the result: form only
_CODE = re.compile(r'(^|[^A-Za-z])([YN]{2})(?![A-Za-z])|(^|[^A-Za-z?])([YN]\?|\?[YN]|\?{1,2})(?![A-Za-z?])|(^|[^A-Za-z])([YN?] ?/ ?[YN?])(?![A-Za-z])|\bA ?[:=]? ?(?:Y|N|\?|yes|no)\b[ ,;/|]*B ?[:=]? ?(?:Y|N|\?|yes|no)')
_NONE = re.compile(r'\W*(none|no (meaningful|close|clear|EP|counterpart)|n/a)\b|[-–—]+\s*$', re.I)


def _named(text, office): return [int(n) for n in re.findall(rf'\b{office}[\s-]*(?:claims?\s*)?(\d{{1,3}})(?!\d|\.\d)', text, re.I | re.A)]


def _row_number(row):
    """The IL claim number of a well-formed record, or None."""
    if not isinstance(row, list) or len(row) != 6 or any(not isinstance(c, str) or len(c) > 6000 or re.search(r'[\x00-\x08\x0b-\x1f]', c) for c in row): return None
    head, ep, code = row[:3]; m = re.match(r'\W*(?:claim )?IL[ -]?(\d{1,3})(?!\d)', head, re.I | re.A); none, bare = _NONE.match(ep), re.match(r'\W*(\d{1,3})\b', ep, re.A)
    if not m or any(not re.search(r'[^\s|]', c) for c in row[:5]): return None
    if not (none or bare or _named(ep, 'EP')) or (bare and not 1 <= int(bare[1]) <= FOREIGN_CLAIMS): return None
    if not _CODE.search(code.strip()) and not (none and _NONE.match(code)): return None
    everything = ' '.join(row)
    if any(not 1 <= n <= FOREIGN_CLAIMS for n in _named(everything, 'EP')) or any(not 1 <= n <= CLAIMS for n in _named(everything, 'IL')): return None
    return int(m[1])


def valid(value):
    """The result without its request number, or None if anything in it is not as agreed. Says nothing about its correctness."""
    if not isinstance(value, dict) or set(value) != _FIELDS or value['status'] not in STATUSES: return None
    if any(type(value[k]) is not bool for k in ('sent', 'mode_verified', 'documents_verified')) or not re.fullmatch('T6-[A-Z2-9]{8}', str(value['code'])): return None
    if not isinstance(value['foreign'], str) or _sha(value['foreign']) != FOREIGN_SHA256: return None
    if not isinstance(value['times'], dict) or not set(value['times']) <= set(TIMES) or any(type(t) not in (int, float) or not 0 <= t < 86400 for t in value['times'].values()): return None
    code = lambda c: isinstance(c, str) and re.fullmatch('[A-Z_]{3,40}', c)
    numbers = lambda x: isinstance(x, list) and len(x) <= 999 and all(type(n) is int and 0 <= n <= 999 for n in x)
    for k in ('warnings', 'codes'):
        if not isinstance(value[k], list) or len(value[k]) > 40 or not all(map(code, value[k])): return None
    for k in ('notes', 'faults'):
        if not isinstance(value[k], list) or len(value[k]) > 40 or any(not isinstance(x, dict) or set(x) != {'code', 'claims'} or not code(x['code']) or not numbers(x['claims']) for x in value[k]): return None
    c, rows, words = value['counts'], value['rows'], value['definitions']
    if c is not None and (not isinstance(c, dict) or set(c) != {'expected', 'records', 'complete', 'missing', 'duplicated'} or any(type(c[k]) is not int or not 0 <= c[k] <= 999 for k in ('expected', 'records', 'complete')) or not numbers(c['missing']) or not numbers(c['duplicated'])): return None
    if value['status'] != 'complete': return {k: v for k, v in value.items() if k != 'request_id'} if rows == [] and words == [] else None
    if not (value['sent'] and value['mode_verified'] and value['documents_verified']) or value['codes'] or value['faults'] or not c or c['complete'] != CLAIMS or c['missing'] or c['duplicated']: return None
    if not isinstance(words, list) or any(not isinstance(w, str) for w in words) or sum(map(len, words)) > 6000: return None
    if not isinstance(rows, list) or len(rows) != CLAIMS or {_row_number(r) for r in rows} != set(range(1, CLAIMS + 1)): return None
    return {k: v for k, v in value.items() if k != 'request_id'}


# ---- the session: as on the second page; a combination of inputs is used up once it was offered to the extension
def new_state(): return {'entry': '', 'frame': '', 'now': None, 'number': '', 'notes': (None, None), 'active': None, 'used': set(), 'done': '', 'outcome': '', 'results': {}, 'last': None, 'message': ''}


def receive(state, value):
    """Takes one message of the component. True if anything changed."""
    if not isinstance(value, dict): return False
    if value.get('kind') == 'inputs': return _inputs(state, value)
    active = state['active']
    if value.get('kind') not in ('result', 'refused', 'lost') or not active or value.get('request_id') != active['request_id']: return False   # late, repeated or foreign
    state['active'], state['done'], state['message'] = None, active['request_id'], ''
    if value['kind'] == 'lost': state['message'], state['outcome'], state['last'] = LOST, 'lost', None; return True   # it may have been sent: stays used up
    if value['kind'] == 'refused': result, state['message'] = None, REFUSED.get(value.get('code'), 'Nothing was started.')
    else: result = valid({k: v for k, v in value.items() if k != 'kind'}) or {'status': 'refused'}
    if result is None or result.get('sent') is False:   # certainly not sent: may be tried again, with the PDF chosen again
        state['used'].discard(active['key']); state['now'] = None; state['notes'] = (state['notes'][0], {'ok': False, 'text': 'Choose the PDF again to try once more.'})
    else: state['results'][active['key']] = result
    state['last'], state['outcome'] = result, result['status'] if result else 'refused'
    return True


def _inputs(state, value):
    if set(value) != {'kind', 'frame', 'entry', 'number', 'pdf_sha256'} or any(not isinstance(v, str) for v in value.values()): return False
    if not _HEX.fullmatch(value['entry']) or not _HEX.fullmatch(value['frame']) or value['entry'] == state['entry'] or len(value['number']) > 20 or len(value['pdf_sha256']) > 64: return False
    if (active := state['active']) and active['frame'] == value['frame']: state['used'].discard(active['key'])   # the same component reports new inputs, so it had not begun
    state['active'], state['last'], state['message'], state['entry'], state['frame'] = None, None, '', value['entry'], value['frame']
    (number, number_note), (pdf, pdf_note) = check_number(value['number']), check_pdf(value['pdf_sha256'])
    state['now'], state['number'], state['notes'] = (number, pdf) if number and pdf else None, number or '', (number_note, pdf_note)
    if state['now'] is None: return True
    if state['now'] in state['used']: state['message'] = 'This combination was already assessed on this page. For a further, separate repetition, load the page anew and make both inputs again.'
    else:
        state['used'].add(state['now'])
        state['active'] = {'request_id': secrets.token_hex(16), 'entry': value['entry'], 'frame': value['frame'], 'key': state['now']}
    return True


def shown(state):
    """The result that belongs to the present inputs, or None."""
    return state['last'] or (state['results'].get(state['now']) if state['now'] else None)


def title(state):
    """The browser tab says what this page shows now."""
    name = f' – IL{state["number"]}' if state['number'] else ''
    if state['active']: return f'Assessing{name}'
    if result := shown(state): return {'complete': '✓ Completed', 'stopped': 'Stopped'}.get(result['status'], '⚠ Attention required') + name
    return f'⚠ Attention required{name}' if state['message'] else 'Published claims'


def bridge(state):
    active, notes = state['active'], state['notes']
    return _component(go={'request_id': active['request_id'], 'entry': active['entry']} if active else None, entry=state['entry'], done=state['done'], outcome=state['outcome'], number_note=notes[0], pdf_note=notes[1], key='claims_inputs', default=None)

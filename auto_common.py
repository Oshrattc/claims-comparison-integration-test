"""The two inputs of the automatic page: their check on the server, and the rule when a run may start. Everything is kept per session.

A run is offered to the component once for each accepted combination of number and PDF. A combination is used up when it is offered, and
becomes free again only if the question was certainly not sent. What came back is checked by the same code as on the first page.
The component is told what is shown for which request, so that the extension can announce the end only when the examiner can see it."""
import base64
import binascii
import hashlib
import re
import secrets
from pathlib import Path

import streamlit.components.v1 as components

from assistant_common import valid

NUMBER = '999999'                                                                     # invented; no such application
PDF_SHA256 = '66768120dd6d7cabdfdefe9cf92f9145b2837a5773a84faef3d9b31f7721bd74'   # the one invented document
_component = components.declare_component('assessment_bridge', path=str(Path(__file__).resolve().parent / 'auto_component'))
_HEX = re.compile('[0-9a-f]{32}')
REFUSED = {'BUSY': 'Another test is still running in this browser. Nothing new was started. Wait until it has ended, then choose the PDF again.',
           'NOT_CONFIRMED': 'The extension did not see both inputs being made on this page. Nothing was started. Enter the number and choose the PDF again.',
           'INPUT_NOT_ACCEPTED': 'The extension did not accept the inputs. Nothing was started.', 'USED': 'This request was already used. Nothing was started. Choose the PDF again.'}

LOST = 'The connection to the extension was lost, so the outcome cannot be shown here. Look at the extension window or the conversation, then load this page anew.'


def check_number(text):
    """(number or None, note)"""
    if not text.strip(): return None, None
    m = re.fullmatch(r'(?:IL ?)?([0-9]{6})', text.strip(), re.I | re.A)
    if not m: return None, {'ok': False, 'text': 'Not a valid application number: six digits are needed, with or without "IL" before them.'}
    if m[1] != NUMBER: return None, {'ok': False, 'text': 'This test accepts only its own invented application number.'}
    return m[1], {'ok': True, 'text': 'Accepted.'}


def check_pdf(text):
    """(SHA-256 or None, note)"""
    if not text: return None, None
    try: data = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError): data = b''
    if not data.startswith(b'%PDF-'): return None, {'ok': False, 'text': 'This is not a PDF file that can be used here.'}
    found = hashlib.sha256(data).hexdigest()
    if found != PDF_SHA256: return None, {'ok': False, 'text': 'This is not the invented claims document of this test.'}
    return found, {'ok': True, 'text': 'Accepted.'}


def new_state(): return {'entry': '', 'frame': '', 'now': None, 'notes': (None, None), 'active': None, 'used': set(), 'done': '', 'outcome': '', 'results': {}, 'last': None, 'message': ''}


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
    if set(value) != {'kind', 'frame', 'entry', 'number', 'pdf'} or any(not isinstance(v, str) for v in value.values()): return False
    if not _HEX.fullmatch(value['entry']) or not _HEX.fullmatch(value['frame']) or value['entry'] == state['entry'] or len(value['number']) > 20 or len(value['pdf']) > 1_400_000: return False
    if (active := state['active']) and active['frame'] == value['frame']: state['used'].discard(active['key'])   # the same component reports new inputs, so it had not begun
    state['active'], state['last'], state['message'], state['entry'], state['frame'] = None, None, '', value['entry'], value['frame']
    (number, number_note), (pdf, pdf_note) = check_number(value['number']), check_pdf(value['pdf'])
    state['now'], state['notes'] = (number, pdf) if number and pdf else None, (number_note, pdf_note)
    if state['now'] is None: return True
    if state['now'] in state['used']: state['message'] = 'This combination was already assessed on this page. To assess it again, load the page anew and make both inputs again.'
    else:
        state['used'].add(state['now'])
        state['active'] = {'request_id': secrets.token_hex(16), 'entry': value['entry'], 'frame': value['frame'], 'key': state['now']}
    return True


def shown(state):
    """The result that belongs to the present inputs, or None."""
    return state['last'] or (state['results'].get(state['now']) if state['now'] else None)


def title(state):
    """The browser tab says what this page shows now."""
    if state['active']: return f'Assessing – IL {NUMBER}'
    if result := shown(state): return {'complete': '✓ Completed', 'stopped': 'Stopped'}.get(result['status'], '⚠ Attention required') + f' – IL {NUMBER}'
    return f'⚠ Attention required – IL {NUMBER}' if state['message'] else 'Automatic start'


def bridge(state):
    active, notes = state['active'], state['notes']
    return _component(go={'request_id': active['request_id'], 'entry': active['entry']} if active else None, entry=state['entry'], done=state['done'], outcome=state['outcome'], number_note=notes[0], pdf_note=notes[1], key='auto', default=None)

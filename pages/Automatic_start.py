"""Automatic start: the test runs as soon as the application number and the claims PDF are accepted. There is no start button."""
import streamlit as st

from assistant_common import COLUMNS, TIMES, message
from auto_common import NUMBER, bridge, new_state, receive, shown, title

# Handled without any effect on the result: listed under the technical details, not as warnings, but only if every check was passed.
HANDLED = {'PAGE_LOADED_ANEW', 'MARKER_IN_TABLE', 'INTRODUCTION_LEFT_OUT', 'FINISHED_BUTTONS_MISSING'}
HEADLINES = {'complete': ('success', 'Completed. The answer passed all checks.'), 'withheld': ('error', 'An answer came, but it did not pass the checks. Its text stayed in your browser.'),
             'failed': ('error', 'The test ended with a problem.'), 'interrupted': ('error', 'The test was interrupted.'), 'stopped': ('warning', 'The test was stopped.'),
             'refused': ('error', 'The extension returned something unexpected. It was discarded.')}


def show(result):
    kind, text = HEADLINES[result['status']]
    getattr(st, kind)(text)
    if result['status'] == 'refused': return
    st.write('The question was sent once.' if result['sent'] else 'The question was not sent.')
    for c in result['codes']: st.write('Problem: ' + message(c))
    if result['rows']:
        st.subheader(f'Comparison for IL {NUMBER}')
        st.table({c: [r[i] for r in result['rows']] for i, c in enumerate(COLUMNS)}, hide_index=True)
        st.caption('Written by an AI about two invented documents. References, closest claims, relations and the differences in the last column agree with the known facts of these documents.')
    handled = [c for c in result['warnings'] if result['status'] == 'complete' and c in HANDLED]
    for c in result['warnings']:
        if c not in handled: st.warning(message(c))
    with st.expander('Technical details'):
        if result['times']: st.write('Seconds: ' + ', '.join(f'{t} {result["times"][t]}' for t in TIMES if t in result['times']))
        for c in handled: st.write('Noted, no effect on the result: ' + message(c))


state = st.session_state.setdefault('automatic', new_state())
st.set_page_config(page_title=title(state), layout='wide', initial_sidebar_state='collapsed')
st.title('Claims comparison: automatic start')
if receive(state, bridge(state)): st.rerun()   # the component gets the new state
with st.container(key=f'outcome_{state["done"] or "none"}'):   # the component looks for this name before it reports the outcome as shown
    if state['message']: st.warning(state['message'])
    if state['active'] is None and (result := shown(state)): show(result)
with st.expander('What do Stop and loading the page anew do?'):
    st.write('**Before the question is sent**, Stop ends the test and nothing is sent. Documents already added may remain in the unsent question. **After it is sent**, it cannot be recalled: only the waiting ends.')
    st.write('Loading the page anew never starts anything. It also stops a test whose question was not yet sent; the result of one already sent is not shown here. Both inputs must then be made again.')

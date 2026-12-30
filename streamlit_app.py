"""Claims Comparison Integration Test. One click runs one fixed test with two invented documents; see README.md."""
import streamlit as st

from assistant_common import COLUMNS, TIMES, accept, bridge, message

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
        st.subheader('Comparison')
        st.table({c: [r[i] for r in result['rows']] for i, c in enumerate(COLUMNS)}, hide_index=True)
        st.caption('Written by an AI about two invented documents. References, closest claims and relations agree with the known facts of these documents; the last column is checked for its subject, not for every statement.')
    for c in result['warnings']: st.warning(message(c))
    if result['times']: st.write('Seconds: ' + ', '.join(f'{t} {result["times"][t]}' for t in TIMES if t in result['times']))


def main():
    st.set_page_config(page_title='Claims Comparison Integration Test', layout='wide')
    st.title('Claims Comparison Integration Test')
    st.write('One click runs one fixed test with two invented documents in the assistant that you are signed in to in this Chrome profile. It takes about three minutes.')
    state = st.session_state
    if (result := accept(state, bridge(state))) is not None:
        state['result'] = result
        st.rerun()
    if st.toggle('What does Stop do?'):
        st.write('**Before the question is sent**, Stop ends the test and nothing is sent. Documents that were already added may remain in the unsent question.')
        st.write('**After the question is sent**, it cannot be recalled. Stop only ends the waiting: the assistant may still finish its answer, which stays in its conversation list, and this page does not receive it.')
        st.write('Loading this page anew starts a new session. A question that was not yet sent is then stopped; the result of one already sent is not shown here.')
    if 'result' in state: show(state['result'])


main()

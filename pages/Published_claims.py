"""Published claims: a comparison of two published claim sets starts as soon as number and claims PDF are accepted. No start button."""
from html import escape

import streamlit as st

from published_common import CLAIMS, FOREIGN_CLAIMS, HANDLED, TIMES, bridge, message, new_state, receive, shown, title

HEADLINES = {'withheld': ('error', 'An answer came, but it is not structurally complete, so its text is not shown here. The original answer is in the extension.'),
             'failed': ('error', 'The assessment ended with a problem.'), 'interrupted': ('error', 'The assessment was interrupted.'), 'stopped': ('warning', 'The assessment was stopped.'),
             'refused': ('error', 'The extension returned something unexpected. It was discarded. The original answer is in the extension.')}
MEANING = {'YY': 'same mandatory scope', 'YN': 'IL narrower', 'NY': 'IL broader', 'NN': 'shared core, distinct mandatory features on both sides'}   # as defined in the question
STYLE = """<style>.comparison{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px;line-height:1.45}.comparison th,.comparison td{border:1px solid #c5ccd6;padding:6px 8px;text-align:start;vertical-align:top;white-space:pre-wrap;overflow-wrap:anywhere}
.comparison th{background:#eef2f7;color:#1d2733}.comparison th:nth-child(1){width:13%}.comparison th:nth-child(2){width:14%}.comparison th:nth-child(3){width:11%}.comparison small{display:block;opacity:.75}</style>"""


def table(rows, own, foreign):
    """The records word for word, as plain text: nothing in them is read as markup."""
    heads = [f'{own} claim', f'{foreign} claim counterpart', 'Relative scope', 'IL-only mandatory features', 'EP-only mandatory features', 'Alternatives and qualifications']
    def cell(i, text): return f'<td dir="auto">{escape(text)}{f"<small>{MEANING[text.strip()]}</small>" if i == 2 and text.strip() in MEANING else ""}</td>'
    return STYLE + f'<table class="comparison"><thead><tr>{"".join(f"<th>{escape(h)}</th>" for h in heads)}</tr></thead><tbody>' + ''.join(f'<tr>{"".join(cell(i, c) for i, c in enumerate(r))}</tr>' for r in rows) + '</tbody></table>'


def show(result, own):
    if result['status'] == 'complete':
        st.success(f'Structurally complete: the answer has one readable record for each of the {CLAIMS} claims.')
        st.info('**The technical conclusions have not been checked.** Only the form of the answer was. An AI wrote them; they may be wrong.')
    else: kind, text = HEADLINES[result['status']]; getattr(st, kind)(text)
    if result['status'] == 'refused': return
    st.write(('The question was sent once.' if result['sent'] else 'The question was not sent.') + f' Request {result["code"]}.')
    counts, faults = result['counts'], {f['code']: f['claims'] for f in result['faults']}
    if counts and result['status'] != 'complete': st.write(f'Complete records: {counts["complete"]} of {counts["expected"]}.')
    for c in result['codes']: st.write('Problem: ' + message(c, faults.get(c, ())))
    notes = {**{c: [] for c in result['warnings']}, **{n['code']: n['claims'] for n in result['notes']}}; quiet = [c for c in notes if result['status'] == 'complete' and c in HANDLED]
    for c, claims in notes.items():
        if c not in quiet: st.warning(message(c, claims))
    if result['rows']:
        st.subheader(f'{own} compared with {result["foreign"]}')
        st.caption(f'Documents: published claims of {own} (claims 1 to {CLAIMS}, the PDF chosen above) and of {result["foreign"]} (claims 1 to {FOREIGN_CLAIMS}). Both were identified by their checksums. No examination report was used.')
        if result['definitions']:
            st.write('Abbreviations defined in the answer:'); st.code('\n'.join(result['definitions']), language=None, wrap_lines=True)
        st.html(table(result['rows'], own, result['foreign']))
        st.caption('Scope codes: first letter, does everything within the IL claim also lie within the EP claim; second letter, the reverse. ' + '; '.join(f'{k} = {v}' for k, v in MEANING.items()) + '; ? = could not be decided.')
    st.write('The original answer and the evaluation ZIP: click the extension\'s icon, then "Open assessments and evaluation files". They are forgotten when Chrome is closed.')
    with st.expander('Technical details'):
        if result['times']: st.write('Seconds: ' + ', '.join(f'{name} {result["times"][t]}' for t, name in TIMES.items() if t in result['times']))
        st.write(f'Reasoning mode verified: {"yes" if result["mode_verified"] else "no"}. Both documents verified: {"yes" if result["documents_verified"] else "no"}.')
        for c in quiet: st.write('Noted, no effect on the result: ' + message(c, notes[c]))


state = st.session_state.setdefault('published', new_state())
st.set_page_config(page_title=title(state), layout='wide', initial_sidebar_state='collapsed')
st.title('Claims comparison: published claims')
if receive(state, bridge(state)): st.rerun()   # the component gets the new state
with st.container(key=f'outcome_{state["done"] or "none"}'):   # the component looks for this name before it reports the outcome as shown
    if state['message']: st.warning(state['message'])
    if state['active'] is None and (result := shown(state)): show(result, f'IL{state["number"]}')
with st.expander('What do Stop and loading the page anew do?'):
    st.write('**Before the question is sent**, Stop ends the test and nothing is sent. Documents already added may remain in the unsent question. **After it is sent**, it cannot be recalled: only the waiting ends.')
    st.write('Loading the page anew never starts anything. For a further repetition, load it anew and make both inputs again. The earlier assessment is then no longer shown here, but it remains in the extension until Chrome is closed.')

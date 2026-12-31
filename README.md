# Claims Comparison Integration Test

A feasibility experiment: can a hosted Streamlit page start one fixed test in an assistant that the visitor uses in the visitor's own
browser, without the page ever handling documents, questions or sign-in details?

- One button asks the visitor's own experimental Chrome extension (not published) to run one fixed test with two invented documents
  about a lamp. Without that extension the page does nothing.
- This page sends only a random request number. The documents and the question are inside the extension.
- It receives only five checked table rows, times and status codes, over the visitor's own Streamlit session. They are kept in that
  session's memory and are gone when the page is closed or loaded anew.
- No accounts, keys, files, analytics or database.

Start file: `streamlit_app.py`. Python 3.12.

## Second page: automatic start

The page "Automatic start" has no start button. The visitor enters an invented application number and chooses an invented claims PDF, in
either order; the same fixed test then starts by itself, once.

- The session checks both inputs. Any other number or document is refused; nothing else can be submitted through this page.
- The extension starts only if it has itself seen both inputs being made by hand on this page since it was loaded. Opening or loading the
  page anew starts nothing.
- The chosen PDF is sent to this page's server only for that check. It is not stored.
- The title of the browser tab shows the state: assessing, completed, stopped or attention required.
- The page tells the extension when the outcome is really on the screen; only then is the end announced.

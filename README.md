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

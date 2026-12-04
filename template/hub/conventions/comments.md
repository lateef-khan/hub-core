# Comments and docstrings

For every language. A comment costs the reader time and goes stale when the code changes. Write few, and
make each one count.

- Say why, not what: a reason, a limit, an outside fact (what an API bills, a bug in a library), or the rule
  the code follows. The reader can read what the code does.
  Good: "The session is closed at the end: each open session is a server process of about 100 MB."
  Bad: "Now go through the list and check each item."
- Keep it to one or two lines. If the why needs more than about five lines, put it in the doc page that owns
  the topic, and leave its path in the comment (`docs/erp-app/tracking/easypost.md`).
- Use plain words, the words of the repo's glossary, and the names in [naming.md](naming.md). No filler:
  "simply", "basically", "note that", "it is important to".
- Do not write history ("now", "new", "used to", "changed from", "was"). Say what the code does today. Git
  keeps the past.
- Do not restate a name, a type or a call (`# Save the document` above `doc.save()`).
- When you change code, fix or delete its comment in the same change. A wrong comment is worse than none.
- If you cannot write the why in two plain lines, the code may need a clearer name or a smaller function.
  Fix that first.
- Link the source of copied code or of an outside fact: a spec, an issue, an API page.
- Python docstrings: [python.md](python.md). JSDoc: [javascript.md](javascript.md).

# Ask AI: the stream and the server

What an Ask AI answer costs the ERP's server, as [the route to Agno](agno.md) streams it.

Checked on a test site with the stack's nginx and gunicorn (2 workers of 4 threads, `gthread`, the image's defaults):

- The answer streams through both: parts 2 seconds apart reach the browser 2 seconds apart.
- Each open chat holds one gunicorn thread, and its database connection, until the answer ends. Each run also makes 5
  short MCP calls back to the ERP, and each needs a thread too. Threads belong to a worker, so a call can wait in a full
  worker while the other has a free thread. Six chats at once ran as fast as one (20 seconds). With seven or eight, tool
  calls waited, and the same answers took 30 to 72 seconds. Other pages stayed fast.
- gunicorn's `--timeout 120` does not stop a long stream: with `gthread` it watches the worker, not one request.
- A site config change reaches the running ERP within 60 seconds (the framework keeps it in memory that long).

More open chats than that need more gunicorn threads (`GUNICORN_THREADS`, `GUNICORN_WORKERS` on the backend).

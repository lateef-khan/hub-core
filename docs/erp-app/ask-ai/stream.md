# Ask AI: the stream and the server

What an Ask AI answer costs the ERP's server, as [one run](one-run.md) goes: the ERP checks and signs, then the
browser and Agno talk through nginx.

Checked on a test site with the stack's nginx and gunicorn (2 workers of 4 threads, `gthread`, the image's defaults),
Agno, and a fake model. Each run made 5 MCP calls back to the ERP, then streamed 10 parts 2 seconds apart:

- The answer streams through nginx: parts 2 seconds apart reach the browser 2 seconds apart, in a real browser too.
- An open chat holds no gunicorn thread. The start route takes under a second (0.08 seconds at most with 24 chats
  at once). Only the agent's MCP calls use gunicorn threads, for a fraction of a second each.
- All chats at once, started in the same second:

  | Chats | Each answer | One MCP call (median, slowest) | Other pages (median, slowest) |
  | --- | --- | --- | --- |
  | 1 | 18 seconds | 0.03, 0.39 seconds | 0.01, 0.01 seconds |
  | 6 | 20 seconds | 0.08, 0.32 seconds | 0.01, 0.01 seconds |
  | 12 | 20 to 22 seconds | 0.12, 0.66 seconds | 0.01, 1.0 seconds |
  | 16 | 20 to 21 seconds | 0.13, 1.5 seconds | 0.01, 0.39 seconds |
  | 24 | 19 to 21 seconds | 0.16, 1.5 seconds | 0.01, 0.13 seconds |

  The slowest MCP calls and pages are in the first seconds, when every chat makes its 5 calls at once.
- nginx cuts an answer with no byte from Agno for 120 seconds (`PROXY_READ_TIMEOUT`). An answer that keeps
  streaming can last longer.
- A site config change reaches the running ERP within 60 seconds (the framework keeps it in memory that long).

Many chats that call many tools at the same moment can still wait for a gunicorn thread for their MCP calls. Then add
threads (`GUNICORN_THREADS`, `GUNICORN_WORKERS` on the backend).

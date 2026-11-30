# What setup sets in Open WebUI for every company

Open WebUI v0.13.0 reads each of these from its database after its first start, so an environment
variable only seeds an empty database. Setup reads each one, and writes it only when it differs, so a
company that changed one by hand has it set back at the next run.

| What | Value | Where |
|---|---|---|
| Tool calling of every agent model | native | the model's `params.function_calling` |
| Skills tool of every agent model | on for an agent that lists `skills`, off for one that lists none | the model's `meta.builtinTools.skills` |
| Other built-in tools of an agent model that sets `builtin_tools` | on only for the ones it lists, off for the rest; `user_input` (Open WebUI's `ask_user`, which waits up to 120 s for a click in a browser) is off unless listed. An agent without the key is left as it is | the model's `meta.builtinTools.<tool>` |
| Files in the prompt, citations, uploads | off, off, on | the agent models' `capabilities`: files are read whole by Open WebUI's grep tools, which it offers while uploads are on and files in the prompt are off |
| Memories in the system prompt | off | admin settings, `ENABLE_MEMORY_SYSTEM_CONTEXT` |
| Splitter, chunk size, overlap, top K | `token`, 2000, 200, 15 | retrieval settings |
| Embedding and the vector database for files | bypassed: files are stored as text | retrieval settings, `BYPASS_EMBEDDING_AND_RETRIEVAL` |
| Context compaction | on (Open WebUI summarizes a chat that passes 80000 tokens; an agent can lower this with `compact_token_threshold`) | chat settings |
| Autocomplete, tags generation, retrieval query generation, follow-up generation | off, off, off, off (each costs model calls) | task settings, `ENABLE_AUTOCOMPLETE_GENERATION`, `ENABLE_TAGS_GENERATION`, `ENABLE_RETRIEVAL_QUERY_GENERATION`, `ENABLE_FOLLOW_UP_GENERATION` |
| Task model | the `task_model` of `agents.yaml`, when it names one | task settings |

Setup never sets these, because they belong to the company: the embedding engine and model
(`RAG_EMBEDDING_ENGINE`, `RAG_EMBEDDING_MODEL`, or Admin Panel > Settings > Documents), the agent
models, web search, the PGVector database, and the document readers (Tika, Docling). The Hub terminal
is off until a company turns it on (`terminal-image/README.md`).

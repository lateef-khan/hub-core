# kb settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_KB_CONFIG` | Path of the YAML file that says where the cards are and how to read them (required) |
| `OPENWEBUI_KB_TOKEN` | When set, a caller must send it as a bearer token |
| `OPENWEBUI_KB_ALLOWED_HOSTS` | Host names the server answers to, with port, separated by commas, such as `hub-agents:8801`. Only loopback names are answered until it is set |
| `QDRANT_API_KEY`, `OPENAI_API_KEY` | Shared names; the keys of the card store and of the embeddings (required) |

The endpoint is `/kb/mcp` on the private port. The YAML file names the store and the embeddings
provider, each with a `kind`:

```yaml
store:                       # where the cards are stored
  kind: qdrant               # the only store built
  url: http://qdrant:6334    # Qdrant's gRPC address (port 6334), not the REST one
  collection: cards
  vector: dense
  sparse:                    # optional: a keyword search beside the dense one (see below)
    vector: bm25
    model: qdrant/bm25
provider:                    # who makes the vector of a question
  kind: openai               # the only provider built
  model: text-embedding-3-small
  dimensions: 1024
fields: { body: body }       # and the rest: see the starter kb.yaml
```

Without `sparse`, the search is the dense vector search alone. With it, `kb` also asks Qdrant for a
keyword (BM25) search of the question, with the same facet filters and no score floor, and Qdrant
merges the ranked lists with reciprocal rank fusion (`k` = 60), so a question that quotes a part
number or a code finds the card that holds it. `vector` is the name of the sparse vector on each
card and `model` is the model Qdrant uses on the question (`qdrant/bm25`). The search with `sparse`
needs Qdrant 1.16.0 or newer, the first release that documents fusion with a set `k`. The cards
must already carry that sparse vector: an existing collection cannot gain one, so the collection is
rebuilt first. Both keys are required inside `sparse`.

A `kind` that is not built is refused, and the log and `/health` say which kinds are. The `Store` trait
stays the swap point inside `kb`; a second store or provider is built when a company needs one, not
before. A company that does not use Qdrant leaves `kb` off (a blank `OPENWEBUI_KB_CONFIG`, set in
`compose.override.yaml`) and connects its own MCP search server under `servers:` in `agents.yaml`, as
any other server, or uses Open WebUI's own Knowledge.

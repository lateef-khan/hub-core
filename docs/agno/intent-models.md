# A company's intent models

How a company trains, tests and packs the two small models of an intent router. Hub Core ships the tools; it never
holds a company's examples or models. The router's folder and its check are in
[agno-image/README.md](../../agno-image/README.md), "Commands".

## The two models

A router reads two classifier models, each a folder of three files:

- `model.onnx`: the sentence body, run by ONNX Runtime, so the Agno image needs no torch.
- `tokenizer.json`: its tokenizer, for the `tokenizers` library.
- `head.json`: `{labels, coef, bias}`, the logistic-regression head, one row of weights and one bias per label.

`intent/` scores the caller's words: one label per intent of `intents.yaml`, and the fallback label (`other`).
`yes_no/` reads the answer to a yes or no question, with the labels `yes` and `no`. A router that never asks one
needs no `yes_no/`. The classifier is `agno-image/hub_agno/intent/classifier.py`.

## The examples

A company's examples are one JSONL file per model, one line per sentence a caller said:

```json
{"text": "where is my order", "label": "order_status"}
```

A line may hold more keys, such as where the sentence came from; training reads only these two. How a person
labels the sentences, and where the company pulls them from, is the company's own choice and code. The files may
hold callers' words, so they stay out of git and out of any public place.

## The commands

`just agents` in a company stack with `agno` (`hub/agents/agents.just`). Each path is from the folder you run it in.

| Recipe | What it does |
| --- | --- |
| `just agents intent-train <examples> <out> [iterations] [held_out]` | Trains a model in the training image, with no network |
| `just agents intent-eval <folder> <model> [show\|write]` | Scores the held-out sentences and picks each intent's thresholds |
| `just agents intent-model-image <folder> <models> <image>` | Checks the folder with the models, then builds the model image |

### Train

The training image is `hub/agents/intent-training/`: Python 3.13, torch for the CPU, SetFit, scikit-learn and ONNX,
at the pins of its `requirements.txt`. Its build downloads the base model,
`sentence-transformers/all-MiniLM-L6-v2` at a fixed revision, so a run needs no network. The recipe builds it
when it changes; the first build takes a few minutes.

`train.py` holds back a quarter of each label's lines (the same lines on each run) in `<out>/held_out.jsonl`. With
`held_out`, it holds back exactly that file's lines instead, so two models can be scored on the same sentences.
SetFit tunes the body on the rest, the head is fitted on its normalised vectors, and the body is exported to ONNX.
Then it reads the files back the way the router's classifier does, and stops if they do not give the trained
body's vectors. A model with two labels gets one row per label, as the classifier needs.

`iterations` is SetFit's pairs per sentence: 10 by default, about 50 minutes on a CPU for 1,000 lines. 1 is a smoke
run that checks the steps in a minute.

### Pick the thresholds

`intent-eval` runs `python -m app.intent_thresholds` in the company's Agno image, so it scores with the router's
own classifier: what it measures is what runs. It prints the accuracy on `<model>/held_out.jsonl` and each intent's
thresholds; `write` puts them into `<folder>/intents.yaml` and changes no other line. A person reviews that change
in the pull request.

For each intent, over the held-out sentences the model gave its label, it picks the lowest score of 0.50, 0.55, up
to 0.95 with at least 5 sentences at or above it, where:

- `answer_at`: 90 % of them are right. A template answer must be right. With no such score it is 0.99, so the
  intent's turns go to the agent.
- `prefetch_at`: 60 % of them are right, and no higher than `answer_at`. A wrong early lookup only costs the lookup.
- `ask_from`, when the intent has one: `prefetch_at`, and at least 0.05 below `answer_at`. A wrong "did you mean"
  costs the caller one "no".

An intent with `answer_at: null` never answers from its template: a person chose that, so only its `prefetch_at`
changes.

### Pack the model image

`intent-model-image` first runs `python -m app.intent_check` on the folder with the models, in the company's Agno
image. Then it builds a model image with no operating system in it:

```text
FROM scratch
/intent/model.onnx  /intent/tokenizer.json  /intent/head.json
/yes_no/model.onnx  /yes_no/tokenizer.json  /yes_no/head.json
```

Only those files go in: not `held_out.jsonl`, not anything else in the folders. The image holds the company's
models, so it is pushed by hand to a private registry, from the computer that holds them; it is not built by CI.
The company's Agno Dockerfile takes it with one line:

```dockerfile
COPY --from=<registry>/<stack>-intent-model:<tag> / /srv/agno/models/<router>/
```

The tag changes by pull request, so a new model reaches the router with a release, like any other change.

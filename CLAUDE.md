# Understudy

Build brief for Claude Code. Understudy is a working name: if it changes, rename it everywhere.

## The project

Understudy is an open-source Python kit. It trains a small model to do one narrow job that an agent now pays a big model for, proves with tests that the small model is good enough, and switches traffic over safely.

v1 does one job: turn the text of an Indian GST invoice into JSON.

1. **Generate:** code writes synthetic invoices with an answer key, in at least 12 layouts.
2. **Teach:** the teacher model extracts each invoice. Every call is saved as a trace.
3. **Check:** label-free rules accept or reject each teacher answer. The answer key is never used here.
4. **Curate:** keep passing answers, remove duplicates, and split by layout so test layouts never appear in training.
5. **Train:** LoRA fine-tune of the student on a rented RTX 4090.
6. **Evaluate:** score regex rules, the base student, the trained student, the teacher and Gemini on held-out layouts, and write a report card.
7. **Serve:** an OpenAI-compatible router with four modes: off, shadow, canary, full. A student answer that fails the checker falls back to Gemini.
8. **Demo:** a landing page with a live try-it, and a read-only console.

**v2** builds the loop around a real agent, the way a team would use the kit. An example accounts-payable agent, written with LangGraph, sends its model calls through the router. Every agent step is traced with OpenTelemetry. Understudy reads those traces, finds where answers fail, turns each failure pattern into an eval set, trains a better student on fresh teacher answers, and moves traffic only when the evals prove it is safe.

Not in scope: PDFs or images, logins or accounts, billing, more UI than the landing page and the console, a second distilled job, Kubernetes or microservices. The agent is an example client of the kit, not a product. The kit itself works for any job with a structured answer: everything about GST invoices lives in `jobs/gst_invoice/`, and a second job is another folder like it.

## Working with Avaya

Avaya is a full-stack engineer (TypeScript, React, Node, Postgres) learning Python through this project. He must be able to explain every line in an interview.

- Before creating a file, say in 2 or 3 lines what it does and why it exists.
- After writing it, name the 1 or 2 Python ideas it uses, in plain words.
- At the start of a step, ask for every approval it needs in one message: dependencies, spend over $1, anything outside the milestone. Then build the whole step without check-ins, and stop for anything the approvals did not cover.
- Work only on the current milestone. List other work worth doing at the end and leave it alone. Stop at the step's done-when check and let Avaya run it.
- Ask before adding a dependency, a new top-level folder, or anything outside the milestone.
- Propose a commit message after each step. Avaya commits.

## Models

| Role | Model | Runs on |
| --- | --- | --- |
| Teacher: writes the training answers | Qwen3.5-9B | vLLM on the rented 4090; Ollama on the Mac for small tests |
| Big model: baseline and fallback | Gemini 3.1 Flash-Lite | Gemini API, paid by Google AI Pro monthly credits |
| Student: the model we train | Qwen3.5-2B, then try Qwen3.5-0.8B | Trained on the 4090; served by Ollama or llama.cpp on CPU |
| Backup for any Qwen3.5 role | Gemma 4 (E2B as the student) | Same as the role it replaces |

- **Never train on Gemini outputs.** Gemini's API terms bar using it to develop competing models. Training data comes only from Apache-2.0 models.
- The agent's traces often hold Gemini answers (whenever the router serves the big model). Ingested traces keep the model that answered, and curate takes only the teacher's answers. Use the agent's inputs freely; re-run the teacher on them for training answers.
- Model names and ids live in `understudy.toml`, never in code. Confirm exact Hugging Face ids at setup.
- Gemini calls: thinking off; Batch API for any run over 500 requests.

## Stack

- Python 3.12, uv, Ruff for lint and format, pytest, GitHub Actions CI.
- Pydantic for every data shape that crosses a file or network boundary.
- Typer for the CLI; Rich for tables, progress bars and colour.
- `google-genai` for Gemini; `httpx` for vLLM and Ollama, which both speak the OpenAI API.
- FastAPI and Uvicorn for the router and the demo API.
- LangGraph for the example agent; the OpenTelemetry SDK for its traces.
- Optional dependency groups: `train` (Unsloth, or TRL with PEFT; installed only on the GPU pod) and `mlx` (mlx-lm for small Mac tests).
- `web/`: Next.js App Router, TypeScript, Tailwind.
- A Dockerfile for the API. Apache-2.0 license.

## Repo layout

```
understudy/
├── CLAUDE.md
├── README.md
├── LICENSE
├── pyproject.toml
├── understudy.toml           # models, paths, thresholds, the go-live bar
├── .env.example              # GEMINI_API_KEY and other secrets
├── Dockerfile
├── .github/workflows/ci.yml
├── src/understudy/
│   ├── cli.py                # the list of commands, nothing else
│   ├── commands/             # what each command does and prints
│   │   ├── shared.py         # console, clean stops, cost estimates, running a model
│   │   ├── data.py           # generate, teach, check, curate, train
│   │   ├── scoring.py        # eval, report, gate, freeze-exam
│   │   ├── router.py         # serve, replay
│   │   ├── demo.py           # demo-export: what the public site serves
│   │   ├── agent.py          # agent, ingest
│   │   ├── calls.py          # import, review
│   │   ├── scan.py           # scan
│   │   ├── mining.py         # mine
│   │   └── improve.py        # improve: the whole loop in one command
│   ├── jobs/                 # everything that differs from company to company
│   │   ├── base.py           # the Job object the rest of the kit works with
│   │   └── gst_invoice/      # the example job
│   │       ├── job.py        # JOB: assembles the files below
│   │       ├── schema.py     # Extraction, LineItem, and how to compare them
│   │       ├── prompt.py     # the extraction prompt
│   │       ├── checker.py    # label-free rules, one result per field
│   │       ├── gstin.py      # GSTIN check character and state codes
│   │       ├── layouts.py    # text layout templates
│   │       ├── new_formats.py # four styles kept back to test the improve loop
│   │       ├── generator.py  # synthetic invoices and answer keys
│   │       └── regex_baseline.py # the rules-only baseline
│   ├── config.py             # loads understudy.toml and .env
│   ├── paths.py              # where every generated file lives
│   ├── schemas.py            # Example, Trace, CheckResult, ModelScore, Report
│   ├── traces.py             # read and write JSONL traces
│   ├── models/
│   │   ├── base.py           # the ModelClient interface
│   │   ├── factory.py        # builds the right client for a model name
│   │   ├── openai_compat.py  # vLLM, Ollama, the served student and the router
│   │   ├── gemini.py         # the big model, with cost tracking
│   │   ├── embeddings.py     # text to vectors, for failure mining
│   │   └── rules.py          # a job's baseline, behind the ModelClient interface
│   ├── runner.py             # run a model over invoices, cached by input hash
│   ├── curate.py             # filter, dedupe, split by layout
│   ├── train/
│   │   └── lora.py           # LoRA training and GGUF export, GPU only
│   ├── evaluate.py           # score a model's answers against the answer keys
│   ├── eval_sets.py          # the exam, mined, frozen and reviewed sets; keeps them out of training
│   ├── calls.py              # real calls: read logs, choose which ones a person confirms
│   ├── messages.py           # chat messages, and which calls are the trained step
│   ├── scan.py               # which of an agent's steps could a small model take over?
│   ├── answer_shape.py       # can a rule check a step's answers, or are they free text?
│   ├── gate.py               # may a new student replace the current one?
│   ├── report.py             # report card JSON and Rich tables
│   ├── router/
│   │   ├── app.py            # FastAPI: builds the server, and what the pages read
│   │   ├── try_it.py         # the try-it box: samples, saved answers and live runs
│   │   ├── chat.py           # /v1/chat/completions: the trained step or any other step
│   │   ├── passthrough.py    # other steps go to the big model unchanged, tools and streams too
│   │   ├── state.py          # what every request handler needs
│   │   ├── modes.py          # off, shadow, canary, full
│   │   ├── safety.py         # the safety switch and its alert log
│   │   ├── replay.py         # replay requests, log agreement and fallback
│   │   ├── demo.py           # demo samples, snapshot and rate limit
│   │   └── schemas.py        # router and demo API shapes
│   ├── console/              # the console page's data
│   │   ├── schemas.py        # what the page shows
│   │   ├── runs.py           # OpenTelemetry spans to agent runs
│   │   └── build.py          # collects everything into one snapshot
│   ├── agent/
│   │   ├── graph.py          # the LangGraph accounts-payable agent
│   │   ├── steps.py          # its two smaller model steps: file an invoice, write a note
│   │   └── tracing.py        # OpenTelemetry setup and span export
│   ├── ingest.py             # OpenTelemetry spans to Trace rows
│   ├── mining.py             # failure clusters to eval sets
│   ├── improve.py            # naming, settings edits and the pull request's text
│   └── pull_request.py       # opens a pull request without touching your files
├── web/                      # Next.js: the landing page and /console
├── scripts/                  # GPU setup: Modal (used in v1) and RunPod
├── demo-data/                # what the public demo serves, written by demo-export
├── data/                     # git-ignored
├── runs/                     # git-ignored, one folder per run
└── tests/                    # mirrors src/understudy
```

## Data formats

JSONL under `data/`, one Pydantic model per row, all defined in `schemas.py`.

- **Example:** id, layout_id, text, answer. The answer's shape comes from the job. In the GST job an example is called an Invoice.
- **Trace:** trace_id, created_at, model, input, output, latency_ms, input_tokens, output_tokens, cost_usd.
- **CheckedTrace:** a trace, one CheckResult per field, and passed.
- **Report card:** `runs/<run_id>/report.json`, shown with Rich in the terminal and on the demo page.

The trace format is the kit's public input: people bring their own logs in it. Keep it stable and document it in the README.

## CLI

| Command | What it does |
| --- | --- |
| `understudy generate --count 200` | Writes invoices and answer keys |
| `understudy teach --model qwen-9b` | Runs the teacher and writes traces |
| `understudy check` | Runs the checker on traces |
| `understudy curate` | Builds the train, validation and held-out splits |
| `understudy train` | LoRA training, on the GPU pod only |
| `understudy eval --model <name>` | Scores regex, base, student, teacher or gemini on held-out layouts |
| `understudy report` | Prints the latest report card |
| `understudy serve --mode shadow` | Starts the router |
| `understudy replay --requests 1000` | Replays requests through the router |
| `understudy agent --count 20` | Runs the example agent on fresh invoices, through the router by default |
| `understudy ingest` | v2 step 2: turns the agent's OpenTelemetry spans into traces |
| `understudy eval --model agent` | Scores the answers the agent was served; `--source agent` scores any model on the agent's invoices |
| `understudy import <file>` | v3 step 1: adds calls from someone's own logs to `data/calls.jsonl` |
| `understudy scan` | v3 step 2: ranks the agent's steps by cost and by how easily a small model could take them |
| `understudy review --count 20` | v3 step 1: a person confirms real answers, which become the exam; `--failed` makes tests from the student's failures |
| `understudy teach --source calls` | The teacher answers the real calls nobody reviewed |
| `understudy mine` | v2 step 3: finds and names failure clusters, writes eval sets |
| `understudy eval --model <name> --set all` | Scores a model on every eval set: mined and frozen |
| `understudy freeze-exam <name>` | Saves today's exam as an eval set; run it before changing `heldout_layouts` |
| `understudy gate --candidate <name>` | Decides whether a new student may replace the current one |
| `understudy improve` | The loop in one command: find failures, retrain on Modal, gate, open a pull request |
| `understudy serve --clear-alert` | Lets the student answer again after the safety switch turned it off |

Every command ends with a short Rich summary: what it read, what it wrote, counts, time and cost.

## Code standards

Professional, but readable by someone in their first month of Python.

- Plain functions and small classes. One job per module. Files under about 200 lines, functions under about 30.
- Type hints on every function signature, with built-in types: `list[str]`, `dict[str, int]`, `str | None`.
- Full-word names: `invoice_text`, not `inv_txt`.
- Comments only where the reason isn't obvious, at most 2 lines, never restating the code. Public functions get a one-line docstring. No divider comments, no commented-out code.
- Avoid nested comprehensions, the walrus operator, lambdas (except `key=` when sorting), custom decorators, metaclasses, generators, `functools` tricks, multiple inheritance and clever one-liners. Framework decorators (FastAPI routes, Typer commands, pytest fixtures) are fine.
- Sync code everywhere except the router, which uses plain `async def` with `httpx.AsyncClient`.
- Config comes from `understudy.toml`; secrets come from `.env`, which is never committed. Keep `.env.example` current.
- Raise errors with a clear message. No bare `except`. No `print` in library code; only the CLI prints, with Rich.
- Tests mirror modules. The GSTIN check and the checker are the core: test every rule, passing and failing.
- A step is done only when `uv run ruff format`, `uv run ruff check` and `uv run pytest` all pass.
- While working, run the tests for what you changed. Run ruff format, ruff check and the full pytest once at the end of a step.
- Keep live model runs small (two dozen invoices or fewer), say what each cost, and don't re-run passing checks or benchmarks unless asked.

## Cost rules

- Cache model answers by input hash, so a re-run never pays twice.
- Before any run estimated over $1, print the estimate and ask to confirm.
- The training script prints the run's cost at the end and reminds Avaya to terminate the pod.
- Every report card records its run's cost.

## Rules

- Every invoice is synthetic. Say so in the README and on the demo page.
- No EvidentlyAEO code, data, prompts or schema anywhere in this repo.
- The report card is the only source of numbers for the README, posts and resume. Report losses as plainly as wins.
- An invoice in any eval set is never trained on. `eval_sets.py` enforces it for `teach` and `curate`.
- A real call that was trained on is never offered for review, and the exam is reviewed before `teach --source calls` may run.
- Nothing from a real call goes into `demo-data/`, which is public.
- When the exam changes, freeze the old one first. The go-live bar applies to today's exam and every frozen one.
- Write the go-live bar into `understudy.toml` before the first training run.
- The kit outside `jobs/` never imports a job. Only the example agent may, because it is a client of one job. `tests/jobs/test_base.py` enforces it.
- `improve` never changes which model is live. It opens a pull request and a person merges it.
- Once the safety switch turns a student off, only a person turns it back on.
- Credit Agnost AI (YC S26) in the README as the inspiration.

## Milestones

| Week | Build | Done when |
| --- | --- | --- |
| 0 | uv project, layout, Ruff, pytest, CI; Pydantic schemas; clients for Qwen3.5-9B via Ollama and for Gemini; one hand-written sample invoice | The teacher extracts the sample invoice, and Avaya can explain every line |
| 1 | GSTIN module, generator with 12+ layouts, checker, trace writer; `generate`, `teach`, `check` | One command makes 200 invoices, runs the teacher and prints field accuracy |
| 2 | Bulk teacher run on the 4090 (3,000 to 5,000 invoices), curate and split by layout, regex baseline, `eval`, report card v1 | The report card scores regex, the base student and Gemini on held-out layouts |
| 3 | Pod setup script, LoRA training, GGUF export, eval after every run | The student beats regex and its base model, and its gap to Gemini and the teacher is known |
| 4 | Router with shadow, canary and full; checker fallback to Gemini; `replay` | 1,000 replayed requests log agreement and fallback rate |
| 5 | Demo API and page, Dockerfile, deploy (API on the VPS with Coolify, web on Vercel), README | Someone else runs the demo from the README alone |
| 6 | Buffer and polish; publish the repo, and the student on Hugging Face with a model card | Repo and model public, demo live, CI green |

v1 status (2026-12-20): weeks 0 to 5 are built, except the replay and the deploy. The student beats regex and its base model, but does not clear the go-live bar (checker pass 62.0% against 75%). The rest of v1 moves into v2 step 5.

### v2: the loop around a real agent

| Step | Build | Done when |
| --- | --- | --- |
| 1. Agent | `agent/graph.py`: an accounts-payable agent in LangGraph (extract, validate, then approve or send to review). Its extract step calls `[agent] model`, the router by default, like any OpenAI-compatible API; `understudy agent` | With the router running, `understudy agent --count 20` prints each invoice's decision, the reasons, and which model answered |
| 2. Tracing | OpenTelemetry spans for every agent step, named by the GenAI semantic conventions and written to `data/otel/`; `ingest.py` turns the model-call spans into Trace rows; `understudy ingest` | `check`, `curate` and `eval` run on traces the agent wrote |
| 3. Failure mining | `mining.py`: embed the traces the checker rejected, cluster them, and have the teacher name each cluster; each cluster becomes an eval set in `data/evals/`; `understudy mine` | `understudy mine` lists named failure clusters with counts, and `understudy eval` scores each set |
| 4. Close the loop | Fresh teacher answers for the biggest clusters, retraining, and an eval gate: a new student must beat the last one on every cluster set and on the held-out layouts | The student clears the go-live bar, or the report card says plainly why not |
| 5. Ship | The 1,000-request replay, the API deployed, the student on Hugging Face with a model card, a demo GIF, README v2 | Demo live, model public, CI green |

v2 status (2026-12-22): steps 1 to 3 are built. Mining found that the student's rejections cluster on layouts L12 (it keeps the `#` before the invoice number) and L11 (it copies the IRN). Step 4 ran on 2026-12-22: `student-v2` was trained with L12 in the mix. It gets 90.7% of the frozen `exam-v1` fully right (was 60.0%), but 88.0% of today's exam (was 90.0%), and its checker precision there is 94.96% against 95%. It failed the gate, so the router keeps `student`. Two causes: no training layout prints an IRN, so it copies the IRN on L11; and the teacher drops pack sizes ("25 kg bag") from descriptions, which the checker did not catch. Round two fixes both: training layouts L14 and L15 print an IRN, and the checker rejects item names that are cut short. That rule was written after seeing the exam errors, so its 100% precision there is not a blind result. `student-v3` passed the gate the same day: 99.3% of today's exam fully right (Gemini also 99.3%, the teacher 93.3%, the first student 90.0%) and 98.7% of `exam-v1`. The router now uses it.

The 1,000-request replay ran on 2026-12-22 in shadow mode: no errors, 98.5% of answers matched Gemini on every field, 1.3% rejected by the checker, $1.06. `student-v3` is on Hugging Face at `Avaya03/understudy-gst-invoice-2b`. The improve loop then ran once end to end on 80 wholesale-discount invoices (L18), a style the student had never seen. The safety switch tripped after 20 answers. `student-v4` got all 35 new tests right but fell to 93.3% on today's exam and 92.0% on `exam-v1`, because it copies the IRN on L11 again, so the gate turned it away and `student-v3` stays. That run lost its connection when the Mac slept, so collecting the results is now its own step: `improve --start-at collect`. Step 5 is done: the site went live on 2026-12-25 at `understudy.avayasharma.com` (Vercel), calling the API at `understudy-api.avayasharma.com` (Coolify on the VPS). All 8 samples ran live with every field right, in 39 to 108 seconds each.

LangGraph and OpenTelemetry were approved on 2026-12-20. scikit-learn and Ollama's qwen3-embedding:0.6b were approved for step 3 on 2026-12-21.

### v3: someone else's calls, then freeze

Agreed on 2026-12-25. After step 3 the project gets no more features, and Avaya learns the code.

| Step | Build | Done when |
| --- | --- | --- |
| 1. Accept real calls | The router saves every live call and passes other steps, tools and streams to the big model; `import`; `review` | Calls with no answer key go in, and a scored student comes out |
| 2. Scan | `understudy scan` ranks an agent's steps by cost and by how easily a small model could take them; the example agent gets more model steps | `scan` names the step worth replacing, with its cost |
| 3. UI, UX and speed | Results on the home page, fields shown as they are written, a paste box, a console that explains itself | Avaya is happy to show it |

v3 status (2026-12-25): step 1 is built. The path from a log to a scored student has run on synthetic invoices standing in for a company's log. No student has been trained on real calls yet: that needs a GPU run, about $1. Step 2 is built (2026-12-26): the agent now also files approved invoices under a category and writes the reviewer a note, and `scan` picks invoice reading as the step to replace. Step 3 is built (2026-12-26): the home page shows the results and the scan, a live run fills in field by field, visitors can paste an invoice, and the console explains the safety switch and merges failure groups that are one problem. It goes live once merged to `main` and redeployed in Coolify. The project is then frozen.

## Demo page

Two pages in `web/`, with no logins. The console (`/console`) is read-only and shows the overview, agent traces, failure groups and models from one snapshot, `demo-data/demo/console.json`. The landing page:

- **Try it:** pick a sample invoice or paste one. Samples show the student's saved answer at once, and can be run live, field by field. The last sample is one the student gets wrong.
- **Scan:** what `understudy scan` found in the example agent's calls, and a button that copies `web/public/setup-prompt.txt`: the prompt that sets the scan up in someone else's agent.
- **Report card:** headline numbers and per-field accuracy from the latest run, as charts.
- **Router:** shadow agreement and fallback rate from the last replay.

API: `GET /api/report/latest`, `POST /api/try`, `POST /api/try/stream`, `GET /api/router/stats`, `GET /api/scan`, `GET /api/console`. Pasted text runs only the student and the checker, never Gemini, so the public page can't spend credits. Rate-limit `/api/try` per IP.

The look matches a funded developer-tool startup: a clean layout, one accent colour, light and dark mode, real numbers only, loading and empty states, and it works on mobile.

## README

In this order: a one-line pitch, a demo GIF, headline results, how it works (a Mermaid diagram), a 5-command quickstart, bring your own logs (the trace format, plus a note to check your provider's terms before training on its outputs), the full report card, limits and what's synthetic, credits, license.

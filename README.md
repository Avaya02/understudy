# Understudy

**Train a small model to take over one job from a big one, prove it is good enough, and switch traffic over safely.**

![The demo page: the trained 2B student extracting a held-out invoice, with the checker's verdict on every field](web/public/try-it.png)

Understudy is an open-source Python kit. Version 1 does one job: it turns the text of an Indian GST invoice into JSON. A 9B teacher model labels synthetic invoices, label-free rules throw out its bad answers, a 2B student is LoRA-trained on what is left, and every model is scored on invoice layouts that never appear in training. A router then lets the student answer only where the checker can vouch for it.

## Headline results

From the latest report card (run `20261214-235933`): 150 held-out invoices in 3 layouts (L10, L11, L12) no model trained on. These are the first student's results. The exam has since changed: L12 moved into training, L13 replaced it, and the original exam is kept as a frozen test that every later student must also pass.

| | Student 2B, trained | Base 2B, before training | Teacher 9B | Gemini 3.1 Flash-Lite |
| --- | ---: | ---: | ---: | ---: |
| Field accuracy | **95.3%** | 90.7% | 98.3% | 99.3% |
| Invoices with every field right | **60.0%** | 46.0% | 81.3% | 99.3% |
| Answers the checker accepts | **62.0%** | 46.0% | 83.3% | 99.3% |
| Of those, fully right (checker precision) | **96.8%** | 100.0% | 97.6% | 100.0% |
| Cost per 1,000 invoices | **$0.00** | $0.00 | $0.00 | $1.09 |

- Training helped most on place of supply (71% → 97%) and CGST (89% → 100%).
- It made **invoice number slightly worse** (67% → 64%). On one held-out layout the student copies the `#` from the label into the number.
- The student is **not yet past the go-live bar.** It needs 75% of answers accepted by the checker and has 62%. The router keeps it in shadow or canary mode.
- **Gemini is still far ahead on whole invoices:** 99.3% fully right against the student's 60.0%. The student costs nothing per call and runs on a laptop; Gemini costs $1.09 per 1,000 invoices. The router exists for exactly this gap: the student answers where the checker trusts it, and Gemini answers the rest.

## How it works

```mermaid
flowchart LR
    G[Generate<br/>synthetic invoices,<br/>15 layouts] --> T[Teach<br/>Qwen3.5-9B<br/>extracts each one]
    T --> C[Check<br/>label-free rules,<br/>no answer key]
    C --> K[Curate<br/>keep passes, dedupe,<br/>hold out 3 layouts]
    K --> L[Train<br/>LoRA on Qwen3.5-2B]
    L --> E[Evaluate<br/>held-out layouts,<br/>report card]
    E --> R{Router}
    R -- off / shadow --> B[Big model answers]
    R -- canary / full --> S[Student answers]
    S -- checker fails --> B
```

1. **Generate.** Code writes synthetic invoices, each with an answer key, in 15 text layouts.
2. **Teach.** The teacher, Qwen3.5-9B (Apache-2.0), extracts every invoice. Each call is saved as a trace.
3. **Check.** Rules accept or reject each answer without the answer key. They check the GSTIN check character, a valid state code for the place of supply, the tax arithmetic (CGST and SGST inside a state, IGST across states), the CGST Rule 46 invoice-number format, and that every value is actually printed in the text, with item names printed in full.
4. **Curate.** Keep passing answers, drop duplicates, and remove the held-out layouts (L10, L11, L13) and every invoice in a saved eval set.
5. **Train.** bf16 LoRA on Qwen3.5-2B with Unsloth, on one rented GPU, exported as a Q8_0 GGUF.
6. **Evaluate.** Score the regex baseline, the base student, the trained student, the teacher and Gemini on held-out layouts. The base model is scored in the same Q8_0 format, so the comparison is fair.
7. **Serve.** An OpenAI-compatible router with four modes:
   - **off**: the big model answers everything.
   - **shadow**: the big model answers and the student runs beside it, so agreement can be logged.
   - **canary**: a fixed share of requests try the student first.
   - **full**: every request tries the student first.

   A student answer the checker rejects is never served; the big model answers instead.
8. **Demo.** One read-only page in `web/`.

### Learning from real traffic

An example accounts-payable agent, built with LangGraph, calls the router for its extraction step and records every step with OpenTelemetry. Understudy then closes the loop:

1. **Ingest** the agent's spans as traces.
2. **Mine** the answers the checker rejected: embed them, cluster them, and have the teacher name each cluster. Each cluster becomes an eval set.
3. **Retrain** on fresh teacher answers for the layouts that fail. An invoice in any eval set is never trained on.
4. **Gate** the new student. It must beat the current one on the exam and on every eval set, and clear the go-live bar on today's exam and every frozen past exam.

Training data comes only from the Apache-2.0 teacher. Gemini's outputs are never used for training: its API terms bar using it to build competing models.

## Quickstart

You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
git clone https://github.com/Avaya02/understudy && cd understudy && uv sync
ollama pull qwen3.5:9b-q4_K_M
uv run understudy generate --count 200
uv run understudy teach --limit 50
uv run understudy check
```

`check` prints how many of the teacher's answers the checker accepted, and how many were actually right.

The rest of the pipeline:

| Command | What it does |
| --- | --- |
| `understudy curate` | Builds train and validation sets from checked teacher answers |
| `understudy train` | LoRA training; GPU only (`scripts/modal_run.py` or `scripts/pod_setup.sh`) |
| `understudy eval --model student` | Scores a model on held-out layouts |
| `understudy report` | Prints the report card and the go-live verdict |
| `understudy serve --mode shadow` | Starts the router and the demo API on port 8000 |
| `understudy replay --requests 1000` | Sends fresh invoices through the router and records agreement and fallback |
| `understudy agent --count 20` | Runs the example agent on fresh invoices, through the router |
| `understudy ingest` | Turns the agent's OpenTelemetry spans into traces |
| `understudy mine` | Finds and names failure clusters, and saves each as an eval set |
| `understudy eval --model student --set all` | Scores a model on every saved eval set |
| `understudy freeze-exam exam-v1` | Keeps today's exam as an eval set before the held-out layouts change |
| `understudy gate --candidate student-v2` | Decides whether a new student may replace the current one |
| `understudy demo-export` | Saves the demo's samples and a snapshot for deploying |

Models, paths, thresholds and the go-live bar live in `understudy.toml`. Secrets go in `.env` (copy `.env.example`); only `GEMINI_API_KEY` is needed, and only for the Gemini rows.

### Point an agent at the router

The router speaks the OpenAI chat API, so an existing client switches over by changing its base URL:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="unused")
reply = client.chat.completions.create(
    model="understudy",
    messages=[
        {"role": "user", "content": "Extract the fields from this invoice:\n\n" + invoice_text}
    ],
)
```

Each reply carries an extra `understudy` object: who answered, whether it fell back, which fields failed the checker, and the cost.

## Bring your own logs

Traces are the kit's input format: JSONL, one call per line.

```json
{
  "trace_id": "9f1c…",
  "created_at": "2026-12-13T16:42:10Z",
  "model": "qwen-9b",
  "input": "TAX INVOICE\nInvoice No.: INV/2026-27/0042\n…",
  "output": "{\"invoice_number\": \"INV/2026-27/0042\", …}",
  "latency_ms": 2140,
  "input_tokens": 1180,
  "output_tokens": 412,
  "cost_usd": 0.0,
  "metadata": {"invoice_id": "inv-00042", "layout_id": "L03"}
}
```

`input` is the text the model saw and `output` is its raw reply. `metadata` is optional.

The checker and the JSON schema in v1 are specific to GST invoices; another job needs its own checker. **Before training on another provider's outputs, check its terms.** Several, including Gemini's, forbid using outputs to build competing models.

## Full report card

150 held-out invoices (layouts L10, L11, L12). Latency for local models is from the GPU evaluation run with Ollama; Gemini's is over the network from a laptop. Local models cost nothing per call. Total eval cost: $0.16.

| Model | Field accuracy | Fully right | Checker pass | Checker precision | Mean latency | Cost / 1k |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rules only (regex) | 50.9% | 0.0% | 0.0% | n/a | 0 ms | $0.00 |
| Student before training (Qwen3.5-2B, Q8_0) | 90.7% | 46.0% | 46.0% | 100.0% | 5,560 ms | $0.00 |
| **Student after training** | **95.3%** | **60.0%** | **62.0%** | **96.8%** | **3,373 ms** | **$0.00** |
| Teacher (Qwen3.5-9B) | 98.3% | 81.3% | 83.3% | 97.6% | 8,154 ms | $0.00 |
| Big model (Gemini 3.1 Flash-Lite) | 99.3% | 99.3% | 99.3% | 100.0% | 1,462 ms | $1.09 |

Accuracy by field:

| Field | Regex | Base 2B | Student 2B | Teacher 9B | Gemini |
| --- | ---: | ---: | ---: | ---: | ---: |
| invoice_number | 0% | 67% | 64% | 85% | 99% |
| invoice_date | 67% | 99% | 100% | 100% | 99% |
| seller_gstin | 70% | 99% | 100% | 100% | 99% |
| buyer_gstin | 70% | 85% | 91% | 100% | 99% |
| place_of_supply | 69% | 71% | 97% | 99% | 99% |
| line_items | 0% | 92% | 97% | 98% | 99% |
| taxable_total | 0% | 96% | 100% | 100% | 99% |
| cgst | 85% | 89% | 100% | 100% | 99% |
| sgst | 85% | 100% | 100% | 100% | 99% |
| igst | 82% | 100% | 100% | 100% | 99% |
| grand_total | 33% | 100% | 100% | 100% | 99% |

Gemini's one miss was a single reply that was not valid JSON (a trailing comma), so every field of that invoice counts as wrong. Every model is held to the same rule.

Go-live bar, from `understudy.toml`:

| Check | Student | Needs | Result |
| --- | ---: | ---: | --- |
| Checker pass rate | 62.0% | 75% | fail |
| Checker precision | 96.8% | 95% | pass |

**Verdict: not ready for all traffic. Shadow or canary only.** `understudy serve --mode full` refuses to start until the bar is cleared.

## Limits and what is synthetic

- **Every invoice is synthetic.** They are generated by code, with made-up businesses and random GSTINs that only follow the format rules. Any match with a real business is chance. No real invoice was used anywhere.
- Text only: no PDFs, scans or images.
- 15 layouts is far fewer than real-world variety. Held-out layouts measure generalisation to unseen formats, but only to formats written by the same generator.
- The checker cannot catch every wrong answer. 3.2% of the answers it accepted from the student had at least one wrong field.
- **The go-live bar was written after the first training run, not before as planned.** The thresholds are reasonable, but they were not fixed blind.
- The 1,000-request router replay has not been run yet.

## Deploy

The demo API ships as a Docker image (`Dockerfile`, `docker-compose.yml`) that serves the committed snapshot in `demo-data/` and runs only the student, never the big model. The page in `web/` is a Next.js app; set `NEXT_PUBLIC_API_URL` to the API's address.

To load the student into the Ollama container once:

1. Put `student-q8_0.gguf` in `models/`.
2. Run `docker compose exec ollama sh`.
3. Inside it, create the model with the same Modelfile that `scripts/ollama_import.sh` writes.

## Credits

Inspired by Agnost AI (YC S26). Built with Qwen3.5 (Apache-2.0), Unsloth, Ollama, FastAPI and Next.js.

## License

Apache-2.0. See [LICENSE](LICENSE).

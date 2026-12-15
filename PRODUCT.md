# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Developers who run LLM agents and pay a big hosted model for one narrow, repetitive job. They want to know whether a small model they own can take that job over without hurting quality, and how they would switch to it without breaking production. Confirmed as the only audience of the demo page.

## Product Purpose

Understudy is an open-source Python kit. It trains a small model to do one narrow job an agent now pays a big model for, proves with tests that the small model is good enough, and switches traffic over safely. Version 1 does one job: turning the text of an Indian GST invoice into JSON. Success means the student clears the go-live bar and serves traffic at $0 per call, while wrong answers never reach users.

## Positioning

Small model, proven safe. A fine-tuned 2B model takes over one narrow job at $0 per call. A label-free checker reviews every answer, and anything it rejects goes to the big model instead. Every number comes from invoice layouts the model never trained on. (Confirmed in the interview as the belief a visitor should leave with.)

## Operating Context

- Pipeline: generate synthetic invoices, teach (Qwen3.5-9B labels them), check, curate, train (LoRA on Qwen3.5-2B, one rented GPU), evaluate, serve, demo.
- Developers use it through the `understudy` CLI, the router's OpenAI-compatible `/v1/chat/completions` endpoint, and JSONL traces as the input format.
- The demo page reads the demo API: `GET /api/samples`, `POST /api/try` (student and checker only, rate-limited), `GET /api/report/latest`, `GET /api/router/stats`.

## Capabilities and Constraints

- One job, text only. Not in v1: PDFs or images, logins, billing, a second job, more than one page.
- Every invoice is synthetic; the page must say so.
- The public page never calls the big model; pasted text runs only the student and the checker.
- Never train on Gemini outputs.
- The router replay has not run yet; router numbers show an honest empty state until they exist.
- The student does not yet clear the go-live bar (62.0% checker pass against 75% needed).

## Brand Commitments

- Name: Understudy (a working name; rename everywhere if it changes).
- License: Apache-2.0. Credit Agnost AI (YC S26) as the inspiration.
- Voice: plain and factual. The report card is the only source of numbers, and losses are reported as plainly as wins.

## Evidence on Hand

- Report card `runs/20261214-235933`, also in `demo-data/`: 150 held-out invoices, 5 models.
  - Student: 95.3% field accuracy, 60.0% fully right, 62.0% checker pass, 96.8% checker precision, $0.00 per 1,000.
  - Base 2B: 90.7%, 46.0%. Teacher 9B: 98.3%, 81.3%.
  - Gemini 3.1 Flash-Lite: 99.3%, 99.3%, $1.09 per 1,000. Regex: 50.9%, 0%.
- 8 held-out sample invoices with saved base-model and Gemini answers (`demo-data/demo/samples.jsonl`).
- The trained student runs live through the local API.
- Absent, never to be fabricated: customers, testimonials, usage counts, pricing, a hosted service, router replay numbers, benchmarks beyond the report card.

## Product Principles

1. Prove, don't claim: show the model doing the job, and take every number from the report card.
2. Report losses as plainly as wins.
3. The checker, not hope, decides when the small model answers.
4. Never spend anyone's money by surprise.
5. Traces are the stable public input: bring your own logs.

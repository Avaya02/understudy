---
license: apache-2.0
base_model: Qwen/Qwen3.5-2B
pipeline_tag: text-generation
language:
  - en
tags:
  - gguf
  - lora
  - distillation
  - information-extraction
  - invoices
  - india
---

# Understudy GST invoice 2B

A small model that does one job: it turns the text of an Indian GST invoice into JSON. It is Qwen3.5-2B, fine-tuned with LoRA by [Understudy](https://github.com/Avaya02/understudy), an open-source kit that trains a small model to take over one narrow job from a big one.

**Every invoice used to train and test it is synthetic.** It has not been tested on real invoices.

## Results

150 invoices in three layouts that never appear in training. "Fully right" means all 11 fields match the answer key.

| Model | Fully right | Fully right on the first exam |
| --- | ---: | ---: |
| **This model (v3)** | **99.3%** | **98.7%** |
| Gemini 3.1 Flash-Lite | 99.3% | 99.3% |
| Qwen3.5-9B, the teacher | 93.3% | 81.3% |
| Qwen3.5-2B, before training | 60.0% | 46.0% |

Read these with care:

- This is the third version. The second failed its tests, and the training layouts and one checking rule were changed after looking at those mistakes. So this is not a fully blind result.
- One generator wrote both the training and the test invoices. The layouts differ, but the products, names and number styles come from the same lists.
- One of the three layouts in the first exam was later added to training. The test invoices themselves were not.

## How to use it

It was trained with one exact prompt, which is in `system_prompt.txt`. The user message is `Extract the fields from this invoice:`, a blank line, then the invoice text. Thinking must be off.

With [Ollama](https://ollama.com), download this repo and run:

```bash
ollama create understudy-student-v3 -f Modelfile
```

Then send the prompt above to Ollama's OpenAI-compatible API with `"reasoning_effort": "none"` and `"temperature": 0`.

**Check its answers.** Understudy runs rules on every reply (GSTIN check character, tax arithmetic, every value printed on the page) and sends the ones that fail to a bigger model. Use the model without those checks at your own risk.

## Training

- **Data:** 1,673 examples. Qwen3.5-9B (Apache-2.0) wrote every answer, and only answers that passed the rules were kept. No output from Gemini or any other closed model was used.
- **Method:** LoRA, rank 16, 2 epochs, learning rate 2e-4, with Unsloth on one L40S GPU. About 25 minutes, including labelling and testing.
- **Files:** the merged model as a Q8_0 GGUF, and the LoRA adapter in `lora/`.

## Limits

- Text only. It cannot read PDFs, scans or photos.
- Indian GST invoices only, and it knows 12 layouts from training. Expect more mistakes on formats far from those.
- **It misreads wholesale-discount invoices**, which print a list price, a discount and a net price: it got 66 of 80 synthetic ones wrong by using the wrong price column. Check that quantity × unit price equals the taxable value.
- It is not accounting or tax advice.

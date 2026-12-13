"""LoRA fine-tuning of the student on curated teacher answers. GPU pod only.

Run with: .venv-train/bin/python -m understudy.train.lora
"""

import time
from pathlib import Path

from rich.console import Console

from understudy.config import TrainingSettings, load_config
from understudy.schemas import ChatExample
from understudy.traces import read_jsonl

console = Console()
SEED = 3407


def to_texts(examples: list[ChatExample], tokenizer: object) -> list[str]:
    """Render each conversation with the model's own chat template, thinking switched off."""
    texts = []
    for example in examples:
        messages = [message.model_dump() for message in example.messages]
        texts.append(tokenizer.apply_chat_template(messages, tokenize=False, enable_thinking=False))
    return texts


def train(settings: TrainingSettings, curated_dir: Path) -> Path:
    """Train the LoRA adapter, export a GGUF, and return the output folder."""
    # Unsloth must be imported before transformers and trl so its speed-ups apply.
    from unsloth import FastLanguageModel  # noqa: I001
    from unsloth.chat_templates import train_on_responses_only

    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    train_examples = read_jsonl(curated_dir / "train.jsonl", ChatExample)
    validation_examples = read_jsonl(curated_dir / "validation.jsonl", ChatExample)
    if not train_examples:
        raise SystemExit("No training examples. Run: understudy curate")
    console.print(
        f"Training on {len(train_examples)} examples, {len(validation_examples)} held back."
    )

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=settings.base_model,
        max_seq_length=settings.max_seq_length,
        load_in_4bit=False,
        load_in_16bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=settings.lora_rank,
        lora_alpha=settings.lora_rank,
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=SEED,
        max_seq_length=settings.max_seq_length,
    )
    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=Dataset.from_dict({"text": to_texts(train_examples, tokenizer)}),
        eval_dataset=Dataset.from_dict({"text": to_texts(validation_examples, tokenizer)}),
        args=SFTConfig(
            dataset_text_field="text",
            max_seq_length=settings.max_seq_length,
            per_device_train_batch_size=settings.batch_size,
            gradient_accumulation_steps=settings.gradient_accumulation,
            num_train_epochs=settings.epochs,
            learning_rate=settings.learning_rate,
            warmup_steps=10,
            logging_steps=10,
            eval_strategy="steps",
            eval_steps=50,
            optim="adamw_8bit",
            seed=SEED,
            dataset_num_proc=1,
            output_dir=str(settings.output_dir / "checkpoints"),
            report_to="none",
        ),
    )
    # Learn only the answers, not to repeat the prompt and invoice text.
    trainer = train_on_responses_only(
        trainer,
        instruction_part="<|im_start|>user\n",
        response_part="<|im_start|>assistant\n",
    )
    trainer.train()

    model.save_pretrained(str(settings.output_dir / "lora"))
    tokenizer.save_pretrained(str(settings.output_dir / "lora"))
    model.save_pretrained_gguf(
        str(settings.output_dir / "gguf"),
        tokenizer,
        quantization_method=settings.gguf_quantization,
    )
    return settings.output_dir


def main() -> None:
    """Train, then print the time, the cost and the reminder to stop the pod."""
    started = time.perf_counter()
    config = load_config()
    output_dir = train(config.training, config.pipeline.data_dir / "curated")
    hours = (time.perf_counter() - started) / 3600
    cost = hours * config.training.gpu_usd_per_hour
    console.print(f"Wrote the LoRA adapter and GGUF to {output_dir} in {hours * 60:.0f} minutes.")
    console.print(f"Training cost about ${cost:.2f} at ${config.training.gpu_usd_per_hour}/hour.")
    console.print("[bold yellow]Remember to terminate the pod when you are done.[/bold yellow]")


if __name__ == "__main__":
    main()

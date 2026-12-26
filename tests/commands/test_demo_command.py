import json
from pathlib import Path

from understudy.agent.steps import CATEGORY_PROMPT
from understudy.commands.demo import scan_is_public
from understudy.config import Config, ModelSettings, PipelineSettings
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.paths import Source, calls_path, invoices_path
from understudy.schemas import Trace
from understudy.traces import append_jsonl, write_jsonl

INVOICE = generate_invoices(1, seed=7)[0]


def make_config(tmp_path: Path) -> Config:
    local = ModelSettings(provider="openai_compat", model_id="m", base_url="http://x/v1")
    config = Config(
        models={"student": local, "gemini": local},
        pipeline=PipelineSettings(data_dir=tmp_path / "data", runs_dir=tmp_path / "runs"),
    )
    write_jsonl(invoices_path(config, Source.AGENT), [INVOICE])
    return config


def save_call(config: Config, text: str, step: str) -> None:
    trace = Trace(
        model="gemini",
        input=text,
        output="{}",
        latency_ms=0,
        input_tokens=0,
        output_tokens=0,
        cost_usd=0,
        metadata={"step": step},
    )
    append_jsonl(calls_path(config), trace)


def messages(prompt: str) -> str:
    return json.dumps([{"role": "system", "content": prompt}, {"role": "user", "content": "hi"}])


def test_a_scan_of_the_example_agent_is_public(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    assert scan_is_public(config) is False
    save_call(config, INVOICE.text, "trained")
    save_call(config, messages(CATEGORY_PROMPT), "other")
    assert scan_is_public(config) is True


def test_a_real_invoice_keeps_the_scan_private(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    save_call(config, INVOICE.text, "trained")
    save_call(config, "A REAL INVOICE", "trained")
    assert scan_is_public(config) is False


def test_another_agents_step_keeps_the_scan_private(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    save_call(config, INVOICE.text, "trained")
    save_call(config, messages("You answer our customers."), "other")
    assert scan_is_public(config) is False

"""Run a GPU session on Modal: the first training run, or a retrain after mining.

One-time login:  uvx modal setup
First run:       uvx modal run --detach scripts/modal_run.py
Retrain:         uv run understudy improve, which uploads data/, runs this and gets the results

The pod runs the code that is on your Mac, so nothing has to be pushed first.
"""

import os
import subprocess
import time
from pathlib import Path

import modal

REPO_URL = "https://github.com/Avaya02/understudy.git"
BRANCH = "speedrun"
REPO_DIR = "/root/understudy"
RESULTS_DIR = "/results"
MAC_CODE_DIR = "/mac"
CODE = ["src", "scripts", "pyproject.toml", "uv.lock"]
BASE_GGUF_URL = "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q8_0.gguf"
HOURS = 60 * 60

# Slow installs and model downloads are baked into the image once, so a re-run starts in seconds.
image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install(
        "curl",
        "git",
        "zstd",
        "lshw",
        "pciutils",
        "build-essential",
        "cmake",
        "libcurl4-openssl-dev",
    )
    .env(
        {
            "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "UV_PYTHON_PREFERENCE": "only-managed",
        }
    )
    .run_commands(
        "curl -fsSL https://ollama.com/install.sh | sh",
        "curl -LsSf https://astral.sh/uv/install.sh | sh",
        f"git clone --branch {BRANCH} {REPO_URL} {REPO_DIR}",
        f"cd {REPO_DIR} && uv sync && uv venv .venv-train --python 3.12",
        f"cd {REPO_DIR} && VIRTUAL_ENV=.venv-train uv pip install unsloth -e .",
        "bash -c '(ollama serve > /tmp/ollama.log 2>&1 &)"
        " && until curl -s http://localhost:11434 > /dev/null; do sleep 1; done"
        " && ollama pull qwen3.5:9b-q4_K_M"
        f" && curl -fL -o /tmp/base.gguf {BASE_GGUF_URL}"
        f" && bash {REPO_DIR}/scripts/ollama_import.sh qwen3.5-2b-q8 /tmp/base.gguf"
        " && rm /tmp/base.gguf'",
    )
)

if modal.is_local():
    root = Path(__file__).parent.parent
    for name in CODE:
        local, remote = root / name, f"{MAC_CODE_DIR}/{name}"
        if local.is_dir():
            image = image.add_local_dir(local, remote, ignore=["**/__pycache__"])
        else:
            image = image.add_local_file(local, remote)

app = modal.App("understudy", image=image)
results = modal.Volume.from_name("understudy-results", create_if_missing=True)

RESTORE_CACHE = f"if [ -d {RESULTS_DIR}/data ]; then rm -rf data && cp -r {RESULTS_DIR}/data .; fi"

# Fail fast if Ollama runs on the CPU: the teacher run would then take many hours.
GPU_CHECK = """
curl -s http://localhost:11434/api/generate \
  -d '{"model": "qwen3.5-2b-q8", "prompt": "hi", "stream": false, "options": {"num_predict": 1}}' \
  > /dev/null
ollama ps > /tmp/ollama_ps.txt
cat /tmp/ollama_ps.txt
grep -q "100% GPU" /tmp/ollama_ps.txt
"""

SAVE_RESULTS = f"""
mkdir -p data runs
rm -rf {RESULTS_DIR}/data {RESULTS_DIR}/latest
mkdir -p {RESULTS_DIR}/latest
cp -r data {RESULTS_DIR}/data
tar -czf {RESULTS_DIR}/latest/results.tar.gz --exclude='runs/*/checkpoints' \
  --exclude='runs/*/gguf*' --exclude='*.gguf' --exclude='data/otel' --exclude='data/agent' data runs
if [ -f run.log ]; then cp run.log {RESULTS_DIR}/latest/; fi
GGUF="$(find runs -iname '*q8_0*.gguf' ! -iname '*mmproj*' -print -quit)"
if [ -n "$GGUF" ]; then cp "$GGUF" {RESULTS_DIR}/latest/student-q8_0.gguf; fi
"""


def shell(command: str) -> None:
    """Run bash commands in the repo, streaming their output, and stop on the first failure."""
    subprocess.run(["bash", "-c", "set -euo pipefail\n" + command], cwd=REPO_DIR, check=True)


def start_ollama() -> None:
    """Start Ollama in the background with eight parallel slots, then wait until it answers."""
    settings = {**os.environ, "OLLAMA_NUM_PARALLEL": "8", "OLLAMA_CONTEXT_LENGTH": "4096"}
    with open("/tmp/ollama.log", "w") as log:
        subprocess.Popen(["ollama", "serve"], env=settings, stdout=log, stderr=subprocess.STDOUT)
    shell("until curl -s http://localhost:11434 > /dev/null; do sleep 1; done")


# The timeout is the auto-stop: Modal ends the container after 5 hours whatever happens.
@app.function(gpu="L40S", timeout=5 * HOURS, volumes={RESULTS_DIR: results})
def gpu_session(script: str, config: str) -> None:
    """Copy in the Mac's code, run one of the pod scripts on the GPU, and keep the results."""
    started = time.monotonic()
    names = " ".join(CODE)
    shell(f"rm -rf {names} && cp -r {MAC_CODE_DIR}/. .")
    if config:
        os.environ["UNDERSTUDY_CONFIG"] = config
    shell(RESTORE_CACHE)
    start_ollama()
    shell(GPU_CHECK)
    try:
        shell(f"bash scripts/{script} 2>&1 | tee run.log")
    finally:
        shell(SAVE_RESULTS)
        minutes = (time.monotonic() - started) / 60
        Path(RESULTS_DIR, "latest", "minutes.txt").write_text(f"{minutes:.1f}")
        results.commit()


@app.local_entrypoint()
def main(script: str = "pod_run.sh", config: str = "") -> None:
    """Start the GPU session from your Mac, and wait for it."""
    # Modal cancels a .remote() call when the Mac sleeps. A spawned one runs to the end.
    gpu_session.spawn(script, config).get()

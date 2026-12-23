"""Which invoices test a model: the held-out exam, the mined eval sets and the frozen past exams.

One rule protects every score: an invoice in any eval set is never trained on.
"""

from understudy.config import Config
from understudy.jobs.base import load_job
from understudy.paths import Source, evals_dir, invoices_path
from understudy.schemas import Example
from understudy.traces import read_jsonl, write_jsonl

EXAM_NAME = "held-out exam"
FROZEN_FOLDER = "frozen"


class EvalSetError(Exception):
    """Raised when an eval set is missing or would be overwritten."""


def exam_invoices(invoices: list[Example], heldout: list[str], count: int) -> list[Example]:
    """The exam: the first invoices of each held-out layout, the same number from each."""
    exam = []
    for layout_id in heldout:
        of_layout = [invoice for invoice in invoices if invoice.layout_id == layout_id]
        exam += of_layout[: count // len(heldout)]
    return exam


def eval_set_names(config: Config) -> list[str]:
    """Every eval set, named by folder and file, e.g. student/01-hash-prefix."""
    folder = evals_dir(config)
    paths = sorted(folder.rglob("*.jsonl"))
    return [path.relative_to(folder).with_suffix("").as_posix() for path in paths]


def frozen_exam_names(config: Config) -> list[str]:
    """The past exams a student must still clear the go-live bar on."""
    return [name for name in eval_set_names(config) if name.startswith(f"{FROZEN_FOLDER}/")]


def load_eval_set(config: Config, name: str) -> list[Example]:
    """One eval set's invoices, or an error that lists the sets there are."""
    names = eval_set_names(config)
    if name not in names:
        known = ", ".join(names) or "none yet, run: understudy mine"
        raise EvalSetError(f"No eval set '{name}'. Known sets: {known}")
    path = evals_dir(config) / f"{name}.jsonl"
    return read_jsonl(path, load_job(config.job).example_model)


def freeze_exam(config: Config, name: str) -> list[Example]:
    """Save today's exam as an eval set, so changing the exam can never hide a weakness."""
    path = evals_dir(config) / FROZEN_FOLDER / f"{name}.jsonl"
    if path.exists():
        raise EvalSetError(f"{path} already exists. A frozen exam is never changed.")
    invoices = read_jsonl(invoices_path(config), load_job(config.job).example_model)
    exam = exam_invoices(invoices, config.pipeline.heldout_layouts, config.pipeline.eval_count)
    if not exam:
        raise EvalSetError("No held-out invoices to freeze. Run: understudy generate")
    write_jsonl(path, exam)
    return exam


def reserved_texts(config: Config) -> set[str]:
    """The text of every invoice in an eval set. None of these may be trained on."""
    texts = set()
    for name in eval_set_names(config):
        for invoice in load_eval_set(config, name):
            texts.add(invoice.text)
    return texts


def training_invoices(
    invoices: list[Example], heldout: list[str], reserved: set[str]
) -> list[Example]:
    """The invoices the teacher may label: not a held-out layout, and not in any eval set."""
    allowed = []
    for invoice in invoices:
        if invoice.layout_id not in heldout and invoice.text not in reserved:
            allowed.append(invoice)
    return allowed


def known_invoices(config: Config) -> dict[str, Example]:
    """Every invoice with an answer key, from both sources, by id. Used only for grading."""
    example_model = load_job(config.job).example_model
    invoices = {}
    for source in Source:
        for invoice in read_jsonl(invoices_path(config, source), example_model):
            invoices[invoice.id] = invoice
    return invoices

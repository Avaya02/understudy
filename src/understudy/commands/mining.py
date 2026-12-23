"""The mine command: turn the checker's rejections into named eval sets."""

import time

from rich.table import Table

from understudy.commands.shared import client_or_stop, console, stop
from understudy.config import Config, load_config
from understudy.eval_sets import known_invoices
from understudy.jobs.base import load_job
from understudy.mining import MinedCluster, mine_failures
from understudy.models.embeddings import EmbeddingClient
from understudy.paths import checked_path, evals_dir
from understudy.schemas import CheckedTrace, MiningReport
from understudy.traces import read_jsonl, write_jsonl


def mine_command(model: str = "", namer: str = "") -> None:
    """Group the answers the checker rejected, name each group, and save each as an eval set."""
    config = load_config()
    model_name = model or config.router.student
    checked = read_jsonl(checked_path(config, model_name), CheckedTrace)
    if not checked:
        stop(f"No checked traces for {model_name}.", f"Run: understudy check --model {model_name}")
    if all(row.passed for row in checked):
        console.print(f"All {len(checked)} answers passed the checker: nothing to mine.")
        return
    mine_and_save(config, model_name, checked, namer=namer)
    console.print(f"Next: understudy eval --model {model_name} --set all")


def mine_and_save(
    config: Config,
    model_name: str,
    checked: list[CheckedTrace],
    split: bool = False,
    namer: str = "",
) -> MiningReport:
    """Cluster the rejected answers, save an eval set per cluster, and print them.

    split keeps half of each cluster out of its eval set, so a new student can learn from it.
    """
    started = time.perf_counter()
    failures = [row for row in checked if not row.passed]
    embedder = EmbeddingClient(config.mining.embedding_model, config.mining.embedding_url)
    namer_name = namer or config.mining.namer or config.pipeline.teacher
    namer_client = client_or_stop(config, namer_name)
    with console.status(f"Embedding and clustering {len(failures)} rejected answers"):
        result = mine_failures(
            load_job(config.job),
            failures,
            embedder,
            namer_client,
            config.mining.max_clusters,
            known_invoices(config),
            split,
        )
    report = MiningReport(
        model=model_name,
        checked=len(checked),
        rejected=len(failures),
        clusters=[mined.cluster for mined in result.clusters],
    )
    save_eval_sets(config, report, result.clusters)
    console.print(clusters_table(report))
    if result.naming_errors:
        console.print(
            f"[yellow]The namer failed on {len(result.naming_errors)} clusters, so they are "
            f"named by their top field.[/yellow] First error: {result.naming_errors[0]}"
        )
    console.print(
        f"Read {len(checked)} checked {model_name} answers: {len(failures)} rejected. "
        f"Found {len(result.clusters)} clusters; each is now an eval set in "
        f"{evals_dir(config) / model_name}. "
        f"Took {time.perf_counter() - started:.1f}s, cost ${result.cost_usd:.4f}."
    )
    return report


def save_eval_sets(config: Config, report: MiningReport, clusters: list[MinedCluster]) -> None:
    """Write this model's eval sets and report. Other models' sets stay, so the tests only grow."""
    folder = evals_dir(config) / report.model
    for old_set in folder.glob("*.jsonl"):
        old_set.unlink()
    for mined in clusters:
        write_jsonl(folder / f"{mined.cluster.slug}.jsonl", mined.invoices)
    report_json = report.model_dump_json(indent=2)
    (folder / "clusters.json").write_text(report_json, encoding="utf-8")


def clusters_table(report: MiningReport) -> Table:
    """One row per cluster: its name, size, top failed fields and the layouts it came from."""
    table = Table(title=f"Failure clusters in {report.model}'s rejected answers")
    for column in ["Eval set", "Name", "Answers", "Invoices", "Top failed fields", "Layouts"]:
        table.add_column(column, justify="right" if column in {"Answers", "Invoices"} else "left")
    for cluster in report.clusters:
        top_fields = list(cluster.failed_fields.items())[:3]
        fields = ", ".join(f"{field} {count}" for field, count in top_fields)
        layouts = ", ".join(f"{layout} {count}" for layout, count in cluster.layouts.items())
        table.add_row(
            cluster.slug,
            cluster.name,
            str(cluster.answers),
            str(len(cluster.invoice_ids)),
            fields,
            layouts,
        )
    return table

"""Failure mining: group the answers the checker rejected, name each group, make it an eval set."""

import json
import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from pydantic import ValidationError
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize

from understudy.jobs.base import Job
from understudy.models.base import ModelClient, ModelError
from understudy.models.embeddings import EmbeddingClient
from understudy.schemas import CheckedTrace, ClusterName, Example, FailureCluster

INVOICE_CHARACTERS = 800
VALUE_CHARACTERS = 200
EXAMPLES_FOR_NAMER = 3
NAMER_PROMPT = """You name groups of failed model answers so engineers see what goes wrong.
Reply with one JSON object and nothing else: {"name": "...", "description": "..."}
- name: at most 8 words, the shared cause, e.g. "Invoice number copied with its # prefix".
- description: one sentence on what goes wrong, and on which kind of input."""


def failure_text(job: Job, checked: CheckedTrace) -> str:
    """What gets embedded: each failed field, its value and why, then the start of the input."""
    answer = job.parse_or_none(checked.trace.output)
    lines = []
    for result in checked.checks:
        if result.passed:
            continue
        if answer is None:
            lines.append(f"{result.field}: the reply could not be read. {result.reason}")
        else:
            value = json.dumps(getattr(answer, result.field), default=str)[:VALUE_CHARACTERS]
            lines.append(f"{result.field} = {value}: {result.reason}")
    invoice_start = checked.trace.input[:INVOICE_CHARACTERS]
    return "Failed checks:\n" + "\n".join(lines) + "\n\nInvoice:\n" + invoice_start


def choose_labels(vectors: list[list[float]], max_clusters: int) -> list[int]:
    """K-means for every cluster count up to max_clusters; keep the count that separates best."""
    # Unit length, so the distance k-means measures follows cosine similarity.
    matrix = normalize(np.array(vectors))
    distinct_points = len(np.unique(matrix, axis=0))
    best_labels = [0] * len(vectors)
    best_score = -1.0
    for cluster_count in range(2, min(max_clusters, distinct_points - 1) + 1):
        model = KMeans(n_clusters=cluster_count, n_init=10, random_state=0)
        labels = model.fit_predict(matrix)
        # Silhouette: near 1 when every point is much closer to its own cluster than to others.
        score = silhouette_score(matrix, labels)
        if score > best_score:
            best_labels = [int(label) for label in labels]
            best_score = score
    return best_labels


def group_by_label(failures: list[CheckedTrace], labels: list[int]) -> list[list[CheckedTrace]]:
    """The members of each cluster, biggest cluster first."""
    groups: dict[int, list[CheckedTrace]] = {}
    for checked, label in zip(failures, labels, strict=True):
        groups.setdefault(label, []).append(checked)
    return sorted(groups.values(), key=len, reverse=True)


def failed_field_counts(members: list[CheckedTrace]) -> dict[str, int]:
    """How often each field failed in this cluster, most common first."""
    counts = Counter()
    for checked in members:
        for result in checked.checks:
            if not result.passed:
                counts[result.field] += 1
    return dict(counts.most_common())


def namer_prompt(job: Job, members: list[CheckedTrace]) -> str:
    """The failed-field counts, then a few examples for the namer to read."""
    counts = ", ".join(f"{field} {count}" for field, count in failed_field_counts(members).items())
    parts = [f"{len(members)} rejected answers. Failed fields: {counts}."]
    for number, checked in enumerate(members[:EXAMPLES_FOR_NAMER], start=1):
        parts.append(f"Example {number}:\n{failure_text(job, checked)}")
    return "\n\n".join(parts)


def parse_cluster_name(reply_text: str) -> ClusterName:
    """Read the namer's JSON reply, or raise ModelError."""
    start = reply_text.find("{")
    end = reply_text.rfind("}")
    if start == -1 or end < start:
        raise ModelError("The namer's reply contains no JSON object.")
    try:
        return ClusterName.model_validate_json(reply_text[start : end + 1])
    except ValidationError as error:
        raise ModelError(f"The namer's reply is not a name and description: {error}") from error


def fallback_name(members: list[CheckedTrace]) -> ClusterName:
    """A plain name from the most failed fields, for when no model can name the cluster."""
    fields = list(failed_field_counts(members))
    return ClusterName(
        name=f"{fields[0]} failures",
        description=f"Answers rejected on {', '.join(fields[:3])}.",
    )


def name_cluster(
    job: Job, namer: ModelClient, members: list[CheckedTrace]
) -> tuple[ClusterName, float]:
    """Ask the namer for a name; return it and what the call cost. Raises ModelError."""
    response = namer.complete(NAMER_PROMPT, namer_prompt(job, members))
    return parse_cluster_name(response.text), response.cost_usd


def make_slug(position: int, name: str) -> str:
    """A file name from the cluster's rank and name, e.g. 01-invoice-number-copied-with-prefix."""
    words = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"{position:02d}-{words[:40].rstrip('-')}"


def every_other(invoices: list[Example]) -> list[Example]:
    """Half of the invoices, in id order, so the same half is picked every time."""
    return sorted(invoices, key=lambda invoice: invoice.id)[::2]


def eval_set(members: list[CheckedTrace], invoices_by_id: dict[str, Example]) -> list[Example]:
    """The cluster's invoices that have an answer key, once each. Eval needs the key to score."""
    invoices: dict[str, Example] = {}
    for checked in members:
        invoice_id = checked.trace.metadata.get("invoice_id", "")
        if invoice_id in invoices_by_id:
            invoices[invoice_id] = invoices_by_id[invoice_id]
    return list(invoices.values())


@dataclass
class MinedCluster:
    """One named cluster and the invoices of its eval set."""

    cluster: FailureCluster
    invoices: list[Example]


@dataclass
class MiningResult:
    """Everything one mine run found, what naming cost, and why any naming failed."""

    clusters: list[MinedCluster] = field(default_factory=list)
    cost_usd: float = 0.0
    naming_errors: list[str] = field(default_factory=list)


def mine_failures(
    job: Job,
    failures: list[CheckedTrace],
    embedder: EmbeddingClient,
    namer: ModelClient | None,
    max_clusters: int,
    invoices_by_id: dict[str, Example],
    split: bool = False,
) -> MiningResult:
    """Cluster the rejected answers, then name each cluster and build its eval set.

    With split, only half of a cluster becomes the eval set and the rest may be trained on.
    """
    vectors = embedder.embed([failure_text(job, checked) for checked in failures])
    groups = group_by_label(failures, choose_labels(vectors, max_clusters))
    result = MiningResult()
    for position, members in enumerate(groups, start=1):
        cluster_name = fallback_name(members)
        if namer is not None:
            try:
                cluster_name, naming_cost = name_cluster(job, namer, members)
                result.cost_usd += naming_cost
            except ModelError as error:
                result.naming_errors.append(str(error).splitlines()[0])
        invoices = eval_set(members, invoices_by_id)
        if split:
            invoices = every_other(invoices)
        cluster = FailureCluster(
            slug=make_slug(position, cluster_name.name),
            name=cluster_name.name,
            description=cluster_name.description,
            answers=len(members),
            failed_fields=failed_field_counts(members),
            layouts=dict(Counter(invoice.layout_id for invoice in invoices).most_common()),
            invoice_ids=[invoice.id for invoice in invoices],
        )
        result.clusters.append(MinedCluster(cluster, invoices))
    return result

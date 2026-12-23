"""The safety switch: when the student's answers get worse, stop using it and raise an alert."""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from understudy.schemas import StrictModel, utc_now
from understudy.traces import append_jsonl, read_jsonl

logger = logging.getLogger(__name__)


class AlertKind(StrEnum):
    """What happened: the switch turned the student off, or a person allowed it back."""

    TRIPPED = "tripped"
    CLEARED = "cleared"


class Alert(StrictModel):
    """One line of runs/router/alerts.jsonl."""

    created_at: datetime = Field(default_factory=utc_now)
    kind: AlertKind
    student: str
    # Share of the last `answers` the checker accepted, and the least it may be.
    pass_rate: float | None = Field(default=None, ge=0, le=1)
    minimum: float = Field(ge=0, le=1)
    answers: int = Field(ge=0)


def alerts_path(runs_dir: Path) -> Path:
    """Where the switch writes down every trip and every clear."""
    return runs_dir / "router" / "alerts.jsonl"


@dataclass
class SafetySwitch:
    """Watches the student's last answers. Once tripped, only a person can clear it."""

    student: str
    minimum: float
    window: int
    path: Path
    tripped: bool = False
    recent: list[bool] = field(default_factory=list)

    def record(self, passed: bool) -> None:
        """Note one checked answer, and trip when too few of the last ones passed."""
        if self.tripped:
            return
        self.recent = [*self.recent, passed][-self.window :]
        pass_rate = sum(self.recent) / len(self.recent)
        if len(self.recent) == self.window and pass_rate < self.minimum:
            self.tripped = True
            self.log(AlertKind.TRIPPED, pass_rate)
            logger.warning(
                "Safety switch: %s passed only %.0f%% of its last %d checks. "
                "The big model now answers everything.",
                self.student,
                pass_rate * 100,
                self.window,
            )

    def clear(self) -> None:
        """Allow the student back, starting from an empty window."""
        self.tripped = False
        self.recent = []
        self.log(AlertKind.CLEARED, None)

    def log(self, kind: AlertKind, pass_rate: float | None) -> None:
        """Append one alert to the log."""
        alert = Alert(
            kind=kind,
            student=self.student,
            pass_rate=pass_rate,
            minimum=self.minimum,
            answers=len(self.recent),
        )
        append_jsonl(self.path, alert)


def load_switch(student: str, minimum: float, window: int, path: Path) -> SafetySwitch:
    """Make the switch, still tripped if this student's last alert was never cleared."""
    alerts = [alert for alert in read_jsonl(path, Alert) if alert.student == student]
    tripped = bool(alerts) and alerts[-1].kind == AlertKind.TRIPPED
    return SafetySwitch(student, minimum, window, path, tripped)

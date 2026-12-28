"""Decide whether a count may be shown.

Every count that leaves the system passes through here. See docs/04-privacy.md.
"""

import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import duckdb

from .cohort import Filters, find_patients, load_options, split_into_steps
from .config import MINIMUM_COUNT

log = logging.getLogger("clinical_platform.guard")

REFUSAL_MESSAGE = "This count can't be shown, because it could point to a small group of people."
ALL_PATIENTS = "All patients"

Patients = frozenset[str]


@dataclass(frozen=True)
class Step:
    label: str
    count: int


@dataclass(frozen=True)
class Answer:
    count: int
    trail: list[Step]


def too_close(first: Patients, second: Patients) -> bool:
    """True if one group sits inside the other and the difference is 1 to 9 people."""
    if not (first <= second or second <= first):
        return False
    return 0 < abs(len(first) - len(second)) < MINIMUM_COUNT


class Guard:
    """Answers questions, and remembers what was answered so later questions can be compared."""

    def __init__(self, con: duckdb.DuckDBPyConnection, ledger: Path) -> None:
        self._con = con
        self._ledger = ledger
        self._lock = threading.Lock()  # two questions at once must not miss each other
        self._groups: dict[str, Patients] = {}  # in memory only, never written to disk
        self._build_id = con.execute("SELECT build_id FROM build_info").fetchone()[0]
        self.options = load_options(con)

    def _group(self, filters: Filters) -> Patients:
        key = filters.model_dump_json(exclude_none=True)
        if key not in self._groups:
            self._groups[key] = find_patients(self._con, filters)
        return self._groups[key]

    def _read_ledger(self) -> list[Filters]:
        """Answered questions for this build. Read every time, so reset-ledger works at once."""
        if not self._ledger.is_file():
            return []
        entries = [json.loads(line) for line in self._ledger.read_text(encoding="utf-8").splitlines()]
        return [Filters(**entry["filters"]) for entry in entries if entry["build_id"] == self._build_id]

    def _remember(self, questions: list[Filters], known: list[Filters]) -> None:
        with self._ledger.open("a", encoding="utf-8") as handle:
            for question in questions:
                if question not in known:
                    entry = {"build_id": self._build_id, "filters": question.model_dump(exclude_none=True)}
                    handle.write(json.dumps(entry) + "\n")

    def total_patients(self) -> int | None:
        """The size of the whole dataset, or None if even that is too small to show."""
        with self._lock:
            total = len(self._group(Filters()))
        return total if total >= MINIMUM_COUNT else None

    def answer(self, filters: Filters) -> Answer | None:
        """The count with its trail, or None if it must not be shown."""
        with self._lock:
            known = self._read_ledger()
            everyone = self._group(Filters())
            # The number of all patients is public, so it counts as already answered.
            shown = [everyone] + [self._group(question) for question in known]

            final = self._group(filters)
            if len(final) < MINIMUM_COUNT:
                log.info("Refused: small count")
                return None
            if any(too_close(final, other) for other in shown):
                log.info("Refused: too close to an answered question")
                return None

            # The answer is safe. Now keep each step on the way only if it is safe as well.
            shown.append(final)
            trail = [Step(ALL_PATIENTS, len(everyone))]
            answered = [filters]
            waiting: list[str] = []  # labels of hidden steps, joined to the next shown one
            for label, question in split_into_steps(filters, self.options):
                waiting.append(label)
                group = self._group(question)
                if question != filters:
                    if len(group) < MINIMUM_COUNT or any(too_close(group, other) for other in shown):
                        continue
                    shown.append(group)
                    answered.append(question)
                trail.append(Step(". ".join(waiting), len(group)))
                waiting = []

            self._remember(answered, known)
            log.info("Answered")
            return Answer(len(final), trail)

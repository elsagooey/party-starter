#!/usr/bin/env python3
"""Compare critic ON with critic OFF using the round and rating logs.

Reads logs/rounds.jsonl (one line per generated round, written by /api/round) and
logs/feedback.jsonl (one line per rating, written by /api/feedback), joins them on
round_id, and prints one table: overall and for each game mode, critic ON next to
critic OFF, with the difference between them.

    python measure.py
    python measure.py --rounds some/rounds.jsonl --feedback some/feedback.jsonl

Columns (the table header uses the short names in brackets)
    Rounds      rounds generated
    Rated       of those, how many were rated
    Rating      average rating: mean 1-5 rating over the rated rounds
    Fooled      % of players fooled: mean over the rated rounds of (fooled / total answers).
                A round with no answers is left out. Each round counts once, so Trivia's
                many answers per round do not outweigh Imposter's single verdict.
    Secs        average generation seconds, over all rounds
    Drafts      average number of drafts the generator produced, over all rounds

The diff row is critic ON minus critic OFF. A value marked * rests on fewer than 5 rounds:
treat it as noise.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

# Anchored to this file, like the server's log paths, so it works from any directory.
LOGS_DIR = Path(__file__).parent / "logs"
MODE_ORDER = ("imposter", "two_truths", "trivia")
MIN_RELIABLE = 5  # a value built from fewer rounds than this gets a * in the table
SHOW_LINES = 8  # how many bad line numbers to list in a note


class Round(NamedTuple):
    mode: str
    critic_on: bool
    drafts: float
    seconds: float


class Rating(NamedTuple):
    rating: int
    fooled: int
    total: int


@dataclass
class Cell:
    """Everything measured for one (group, critic on/off) pair."""

    rounds: int = 0
    drafts: list[float] = field(default_factory=list)
    seconds: list[float] = field(default_factory=list)
    ratings: list[int] = field(default_factory=list)
    fooled_rates: list[float] = field(default_factory=list)  # one fraction per rated round


# ---------- Reading the logs ----------


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def read_jsonl(path: Path) -> tuple[list[tuple[int, dict]], list[int]]:
    """Return ([(line_number, object), ...], [numbers of lines that were not a JSON object]).

    A line that cannot be read (for example one cut short by a crash) is skipped, never fatal.
    """
    records: list[tuple[int, dict]] = []
    bad: list[int] = []
    with path.open(encoding="utf-8", errors="replace") as log_file:
        for number, line in enumerate(log_file, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except (json.JSONDecodeError, RecursionError):
                bad.append(number)
                continue
            if isinstance(obj, dict):
                records.append((number, obj))
            else:
                bad.append(number)
    return records, bad


def load_rounds(path: Path) -> tuple[dict[str, Round], list[int], int]:
    """Return ({round_id: Round}, bad line numbers, how many ids appeared more than once)."""
    records, bad = read_jsonl(path)
    rounds: dict[str, Round] = {}
    repeated = 0
    for number, rec in records:
        round_id, mode, critic_on = rec.get("round_id"), rec.get("mode"), rec.get("critic_on")
        drafts, seconds = rec.get("drafts"), rec.get("seconds")
        valid = (
            isinstance(round_id, str) and round_id
            and isinstance(mode, str) and mode
            and isinstance(critic_on, bool)
            and _is_number(drafts) and drafts >= 0
            and _is_number(seconds) and seconds >= 0
        )
        if not valid:
            bad.append(number)
            continue
        repeated += round_id in rounds
        rounds[round_id] = Round(mode, critic_on, drafts, seconds)  # a later line replaces an earlier one
    return rounds, sorted(bad), repeated


def load_feedback(path: Path) -> tuple[dict[str, Rating], list[int], int]:
    """Return ({round_id: Rating}, bad line numbers, how many ratings replaced an earlier one).

    A round can be rated more than once (the server does not stop it). The log only ever
    grows, so the latest line is the group's final answer and is the one used.
    """
    records, bad = read_jsonl(path)
    ratings: dict[str, Rating] = {}
    replaced = 0
    for number, rec in records:
        round_id = rec.get("round_id")
        rating, fooled, total = rec.get("rating"), rec.get("fooled"), rec.get("total_answers")
        valid = (
            isinstance(round_id, str) and round_id
            and _is_int(rating) and 1 <= rating <= 5
            and _is_int(total) and total >= 0
            and _is_int(fooled) and 0 <= fooled <= total
        )
        if not valid:
            bad.append(number)
            continue
        replaced += round_id in ratings
        ratings[round_id] = Rating(rating, fooled, total)
    return ratings, sorted(bad), replaced


# ---------- Measuring ----------


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def summarize(rounds: dict[str, Round], ratings: dict[str, Rating]) -> dict[tuple[str, bool], Cell]:
    """Group the rounds by ("Overall" or a mode) and critic on/off."""
    cells: dict[tuple[str, bool], Cell] = defaultdict(Cell)
    for round_id, info in rounds.items():
        rating = ratings.get(round_id)
        for group in ("Overall", info.mode):
            cell = cells[(group, info.critic_on)]
            cell.rounds += 1
            cell.drafts.append(info.drafts)
            cell.seconds.append(info.seconds)
            if rating:
                cell.ratings.append(rating.rating)
                if rating.total > 0:  # nobody answered: nothing to be fooled
                    cell.fooled_rates.append(rating.fooled / rating.total)
    return cells


def group_order(rounds: dict[str, Round]) -> list[str]:
    modes = {info.mode for info in rounds.values()}
    known = [m for m in MODE_ORDER if m in modes]
    return ["Overall", *known, *sorted(modes - set(MODE_ORDER))]


# ---------- Printing ----------

# The four measured columns end in a one-character slot that holds a * (or a space), so
# the digits of starred and unstarred values line up.
HEADERS = ("Group", "Critic", "Rounds", "Rated", "Rating ", "Fooled ", "Secs ", "Drafts ")
LEFT_ALIGNED = 2  # the first two columns are text; the rest are right-aligned numbers


def _show(value: float | None, n: int, pattern: str) -> str:
    """Format a measured value; `n` is how many rounds it rests on."""
    if value is None:
        return "- "
    return pattern.format(value) + ("*" if 0 < n < MIN_RELIABLE else " ")


def cell_values(cell: Cell) -> list[str]:
    fooled = mean(cell.fooled_rates)
    return [
        str(cell.rounds),
        str(len(cell.ratings)),
        _show(mean(cell.ratings), len(cell.ratings), "{:.2f}"),
        _show(None if fooled is None else fooled * 100, len(cell.fooled_rates), "{:.1f}%"),
        _show(mean(cell.seconds), cell.rounds, "{:.1f}"),
        _show(mean(cell.drafts), cell.rounds, "{:.2f}"),
    ]


def diff_values(on: Cell, off: Cell) -> list[str]:
    """ON minus OFF for each measured column; "-" when either side has no value."""

    def diff(a: float | None, b: float | None, pattern: str, scale: float = 1.0) -> str:
        return "- " if a is None or b is None else pattern.format((a - b) * scale) + " "

    return [
        "",
        "",
        diff(mean(on.ratings), mean(off.ratings), "{:+.2f}"),
        diff(mean(on.fooled_rates), mean(off.fooled_rates), "{:+.1f}pt", 100),
        diff(mean(on.seconds), mean(off.seconds), "{:+.1f}"),
        diff(mean(on.drafts), mean(off.drafts), "{:+.2f}"),
    ]


def build_rows(cells: dict[tuple[str, bool], Cell], groups: list[str]) -> list[list[str] | None]:
    """Table body: for each group an ON row, an OFF row and a difference row. None = a rule."""
    rows: list[list[str] | None] = []
    for group in groups:
        on, off = cells.get((group, True), Cell()), cells.get((group, False), Cell())
        if rows:
            rows.append(None)
        rows.append([group, "ON", *cell_values(on)])
        rows.append(["", "OFF", *cell_values(off)])
        rows.append(["", "diff", *diff_values(on, off)])
    return rows


def render_table(rows: list[list[str] | None]) -> str:
    widths = [len(h) for h in HEADERS]
    for row in rows:
        if row:
            widths = [max(w, len(text)) for w, text in zip(widths, row)]

    def line(texts) -> str:
        cells = [
            text.ljust(width) if i < LEFT_ALIGNED else text.rjust(width)
            for i, (text, width) in enumerate(zip(texts, widths))
        ]
        return "  ".join(cells).rstrip()

    rule = "-" * (sum(widths) + 2 * (len(widths) - 1))
    lines = [line(HEADERS), rule]
    lines += [rule if row is None else line(row) for row in rows]
    return "\n".join(lines)


def _line_numbers(numbers: list[int]) -> str:
    shown = ", ".join(str(n) for n in numbers[:SHOW_LINES])
    return shown + (f", and {len(numbers) - SHOW_LINES} more" if len(numbers) > SHOW_LINES else "")


# ---------- Command line ----------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare critic ON with critic OFF using the round and rating logs.",
        epilog="Run `python measure.py` after playing some rounds with the critic both on and off.",
    )
    parser.add_argument("--rounds", type=Path, default=LOGS_DIR / "rounds.jsonl",
                        help="round log (default: logs/rounds.jsonl)")
    parser.add_argument("--feedback", type=Path, default=LOGS_DIR / "feedback.jsonl",
                        help="rating log (default: logs/feedback.jsonl)")
    args = parser.parse_args(argv)

    if not args.rounds.is_file():
        print(f"No round log at {args.rounds}.\n"
              "The server creates it when it generates its first round; play a round, or point "
              "--rounds at a log file.", file=sys.stderr)
        return 1

    notes: list[str] = []
    try:
        rounds, bad_rounds, repeated_rounds = load_rounds(args.rounds)
        if args.feedback.is_file():
            ratings, bad_ratings, replaced = load_feedback(args.feedback)
        else:
            ratings, bad_ratings, replaced = {}, [], 0
            notes.append(f"No rating log at {args.feedback}, so there are no ratings or fooled "
                         "figures yet.")
    except OSError as exc:
        print(f"Could not read a log file: {exc}", file=sys.stderr)
        return 1

    if bad_rounds:
        notes.append(f"Skipped {len(bad_rounds)} unreadable or incomplete line(s) in "
                     f"{args.rounds.name} (line {_line_numbers(bad_rounds)}).")
    if repeated_rounds:
        notes.append(f"{repeated_rounds} round id(s) appear more than once in {args.rounds.name}; "
                     "the last line for each was used.")
    if bad_ratings:
        notes.append(f"Skipped {len(bad_ratings)} unreadable or invalid line(s) in "
                     f"{args.feedback.name} (line {_line_numbers(bad_ratings)}).")
    if replaced:
        notes.append(f"{replaced} rating(s) replaced an earlier rating of the same round; the "
                     "latest rating was used.")
    orphans = [rid for rid in ratings if rid not in rounds]
    if orphans:
        notes.append(f"Ignored {len(orphans)} rating(s) whose round is not in {args.rounds.name}.")

    if not rounds:
        print("The round log has no usable rounds yet.")
        for note in notes:
            print(f"- {note}")
        return 0

    cells = summarize(rounds, ratings)
    rated = sum(len(cells[("Overall", on)].ratings) for on in (True, False) if ("Overall", on) in cells)
    print(f"Critic ON vs OFF: {len(rounds)} round(s), {rated} rated\n")
    print(render_table(build_rows(cells, group_order(rounds))))
    print(f"\n* fewer than {MIN_RELIABLE} rounds behind this value: treat it as noise.")

    for on in (True, False):
        if ("Overall", on) not in cells:
            notes.append(f"No critic {'ON' if on else 'OFF'} rounds yet, so there is nothing to compare.")
    notes.append("Columns: Rating = average 1-5 rating; Fooled = % of players fooled (mean over "
                 "rated rounds of fooled / total answers; rounds with no answers are left out, "
                 "each round counts once); Secs = average generation seconds; Drafts = average "
                 "drafts. diff = ON minus OFF.")
    notes.append("Overall mixes the game modes. If the mix differs between ON and OFF, compare "
                 "the per-mode rows instead.")
    print("\nNotes")
    for note in notes:
        print(f"- {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

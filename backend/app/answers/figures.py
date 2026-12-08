"""Finds the figures in a text and compares them with source values."""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
ORDINAL = r"(?:st|nd|rd|th)?"

# Numbers that are not figures. They are removed in this order.
IGNORED_PATTERNS = [
    re.compile(r"^\s*\d+\.\s", re.MULTILINE),  # list markers: "1. "
    re.compile(r"(?<!\S)\d{1,2}\)\s"),  # list markers: "1) "
    re.compile(r"\b20\d{2}-\d{2}(?:-\d{2})?\b"),  # dates: 2025-12-31, 2025-12
    re.compile(rf"\b\d{{1,2}}{ORDINAL}[ -](?:of )?{MONTH}\b"),  # dates: 31 December, 31-Dec
    re.compile(rf"\b{MONTH} \d{{1,2}}{ORDINAL}\b"),  # dates: December 31
    re.compile(r"(?<![\d.,])20\d{2}(?![\d]|[.,]\d)"),  # years: 2025
    re.compile(r"(?:§|\bsections? )\d+(?:\.\d+)?", re.IGNORECASE),  # policy sections: §3.1
    re.compile(r"\b[A-Z]+(?:-[A-Z]+)*-\d+\b"),  # codes: INV-20005, CC-IT-550
    re.compile(r"\b[A-Za-z]\d+\b"),  # quarters and result IDs: Q1, r1
]

FIGURE = re.compile(
    r"(?<![\d.,])(?P<number>\d+(?:,\d{3})*(?:\.\d+)?)(?:\s?(?P<unit>k|m|thousand|million)\b)?",
    re.IGNORECASE,
)

MULTIPLIERS = {"k": 1_000, "thousand": 1_000, "m": 1_000_000, "million": 1_000_000}


@dataclass(frozen=True)
class Figure:
    """A figure as written: "1.2M" has the number 1.2 and the multiplier 1,000,000."""

    text: str
    number: Decimal
    multiplier: int

    @property
    def value(self) -> Decimal:
        return self.number * self.multiplier

    def matches(self, source: Decimal) -> bool:
        """Whether the source, rounded to the precision of the figure, gives the figure. Signs are ignored."""
        scaled_source = abs(source) / self.multiplier
        rounded_source = scaled_source.quantize(self.number, rounding=ROUND_HALF_UP)
        return rounded_source == self.number


def find_figures(text: str) -> list[Figure]:
    """Return the figures in a text, without dates, policy sections or codes."""
    for pattern in IGNORED_PATTERNS:
        text = pattern.sub(" ", text)
    figures = []
    for match in FIGURE.finditer(text):
        figure = _to_figure(match)
        figures.append(figure)
    return figures


def _to_figure(match: re.Match) -> Figure:
    digits = match["number"].replace(",", "")
    number = Decimal(digits)
    unit = match["unit"] or ""
    multiplier = MULTIPLIERS.get(unit.lower(), 1)
    figure = Figure(text=match[0], number=number, multiplier=multiplier)
    return figure

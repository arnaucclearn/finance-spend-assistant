"""The procurement policy, split into sections so that quotes can be checked."""

import re
from pathlib import Path

SECTION_HEADING = re.compile(r"^## (\d+)\. ")  # "## 3. Approval Thresholds"
SUBSECTION_START = re.compile(r"^(\d+)\.(\d+) ")  # "3.1 Approval is evidenced by..."

MARKDOWN_SYMBOLS = re.compile(r"[*`|#]")
DASHES = re.compile(r"[–—]")
WHITESPACE = re.compile(r"\s+")


class Policy:
    """The policy text. A section includes its subsections: §3 includes §3.1."""

    def __init__(self, text: str):
        self.text = text
        self._sections = self._split_sections(text)

    def has_section(self, section: str) -> bool:
        return section in self._sections

    def section_text(self, section: str) -> str:
        return self._sections[section]

    def contains_quote(self, section: str, quote: str) -> bool:
        """Whether the section contains the quote, ignoring case, whitespace, Markdown and dash style."""
        section_text = self._normalize(self._sections[section])
        quote_text = self._normalize(quote)
        if quote_text == "":
            return False
        return quote_text in section_text

    def _split_sections(self, text: str) -> dict[str, str]:
        sections = {}
        current_sections = []
        for line in text.splitlines():
            current_sections = self._sections_of_line(line, current_sections)
            for section in current_sections:
                previous_text = sections.get(section, "")
                sections[section] = previous_text + line + "\n"
        return sections

    def _sections_of_line(self, line: str, current_sections: list[str]) -> list[str]:
        """Return the sections a line belongs to: the current ones, unless it starts a new one."""
        heading = SECTION_HEADING.match(line)
        if heading:
            return [f"§{heading[1]}"]
        subsection = SUBSECTION_START.match(line)
        if subsection:
            return [f"§{subsection[1]}", f"§{subsection[1]}.{subsection[2]}"]
        return current_sections

    def _normalize(self, text: str) -> str:
        text = MARKDOWN_SYMBOLS.sub(" ", text)
        text = DASHES.sub("-", text)
        text = text.replace("“", '"').replace("”", '"').replace("’", "'")
        text = WHITESPACE.sub(" ", text)
        text = text.strip(" .\"'")
        return text.lower()


def load_policy(path: Path) -> Policy:
    text = path.read_text()
    policy = Policy(text)
    return policy

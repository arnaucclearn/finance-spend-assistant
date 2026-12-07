"""PreToolUse hook: block Bash commands that reference a secrets file.

A secrets file is `.env` or `.env.<suffix>` (`.env.local`, `.env.example`...),
the same files denied to Read and Edit in the user settings.

Contract: reads the hook event as JSON from stdin. Exits with 2 and the reason
on stderr to block the call, or with 0 to let it through.

Limit: it inspects the command text, so it does not catch a file name built at
run time (`cat .e''nv`, `open('.e' + 'nv')`). It is one layer, not the only one.
"""

import json
import re
import sys

# `.env` as a path component: not preceded by a word character, dot or dash
# (`os.environ`, `prod.env`, `.venv` don't match) and not followed by a word
# character or dash (`.envrc` doesn't match; `.env.local` does).
SECRETS_FILE = re.compile(r"(?<![\w.-])\.env(?![\w-])")

BLOCK_REASON = (
    "Blocked by the guard_secrets hook: the command references a secrets file (.env). "
    "Secrets must never be read. Knowing that the file exists is enough; "
    "do not try another way to read it."
)


def _read_command():
    event = json.load(sys.stdin)
    tool_input = event.get("tool_input", {})
    command = tool_input.get("command", "")
    return command


def _references_secrets(command):
    match = SECRETS_FILE.search(command)
    return match is not None


def main():
    command = _read_command()
    if not _references_secrets(command):
        return 0
    print(BLOCK_REASON, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

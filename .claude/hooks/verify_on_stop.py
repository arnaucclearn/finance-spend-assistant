"""Verification loop for a Python project: lint the edited files and run the tests before Claude stops.

One mode per hook:
- `record` (PostToolUse on Edit|Write): appends the edited `.py` file to the session's edit log.
- `stop` (Stop): if the session edited `.py` files, runs the lint command on them and then the
  test command. If a check fails, exits with 2 and the tail of its output on stderr, so Claude
  keeps working. If the checks still fail on the retry (`stop_hook_active`), lets Claude stop and
  warns the user with `systemMessage`. Turns without `.py` edits run nothing.

The edit log is one file per session in the system temp directory, never in the repo.
The commands run from the project root (`CLAUDE_PROJECT_DIR`).

Usage:
    verify_on_stop.py record
    verify_on_stop.py stop --lint "<command>" --tests "<command>"
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

LOG_DIR = Path(tempfile.gettempdir()) / "claude-verify-on-stop"
OUTPUT_TAIL_LINES = 40
WARNING_MAX_CHARS = 2000

FAILURE_INSTRUCTIONS = (
    "Blocked by the verify_on_stop hook: the checks fail after your edits. "
    "Fix the cause in the code (do not weaken, skip or delete tests), then finish."
)


def _parse_args():
    parser = argparse.ArgumentParser(description="Lint the edited files and run the tests before Claude stops.")
    subparsers = parser.add_subparsers(dest="mode", required=True)
    subparsers.add_parser("record", help="PostToolUse: record the edited .py file")
    stop_parser = subparsers.add_parser("stop", help="Stop: run the checks if .py files were edited")
    stop_parser.add_argument("--lint", required=True, help="lint command; the edited files are appended to it")
    stop_parser.add_argument("--tests", required=True, help="test command")
    args = parser.parse_args()
    return args


def _edit_log_path(session_id):
    log_path = LOG_DIR / f"{session_id}.txt"
    return log_path


def _record(event):
    tool_input = event.get("tool_input", {})
    file_path = tool_input.get("file_path", "")
    if not file_path.endswith(".py"):
        return 0
    LOG_DIR.mkdir(exist_ok=True)
    log_path = _edit_log_path(event["session_id"])
    with log_path.open("a") as log:
        log.write(file_path + "\n")
    return 0


def _edited_files(log_path):
    """Return the logged files that still exist, without duplicates, in edit order."""
    files = []
    logged_files = log_path.read_text().splitlines()
    for file_path in logged_files:
        is_new = file_path not in files
        if is_new and Path(file_path).exists():
            files.append(file_path)
    return files


def _run_check(command, project_dir):
    """Run a check; return None if it passes, or a report with the tail of its output."""
    result = subprocess.run(command, cwd=project_dir, capture_output=True, text=True)
    if result.returncode == 0:
        return None
    output = result.stdout + result.stderr
    tail_lines = output.splitlines()[-OUTPUT_TAIL_LINES:]
    tail = "\n".join(tail_lines)
    command_text = shlex.join(command)
    report = f"$ {command_text}\n{tail}"
    return report


def _lint_report(edited_files, lint, project_dir):
    if not edited_files:
        return None
    lint_command = shlex.split(lint) + edited_files
    report = _run_check(lint_command, project_dir)
    return report


def _failed_checks(log_path, args, project_dir):
    reports = []
    edited_files = _edited_files(log_path)
    lint_report = _lint_report(edited_files, args.lint, project_dir)
    if lint_report is not None:
        reports.append(lint_report)
    tests_command = shlex.split(args.tests)
    tests_report = _run_check(tests_command, project_dir)
    if tests_report is not None:
        reports.append(tests_report)
    return reports


def _warn_user(details):
    summary = details[:WARNING_MAX_CHARS]
    message = f"verify_on_stop: the checks still fail after one retry; Claude was allowed to stop.\n\n{summary}"
    output = {"systemMessage": message}
    print(json.dumps(output))


def _stop(event, args):
    log_path = _edit_log_path(event["session_id"])
    if not log_path.exists():
        return 0
    session_dir = event.get("cwd", ".")
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR", session_dir)
    reports = _failed_checks(log_path, args, project_dir)
    if not reports:
        log_path.unlink()
        return 0
    details = "\n\n".join(reports)
    if event.get("stop_hook_active"):
        log_path.unlink()
        _warn_user(details)
        return 0
    print(f"{FAILURE_INSTRUCTIONS}\n\n{details}", file=sys.stderr)
    return 2


def main():
    args = _parse_args()
    event = json.load(sys.stdin)
    if args.mode == "record":
        exit_code = _record(event)
    else:
        exit_code = _stop(event, args)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())

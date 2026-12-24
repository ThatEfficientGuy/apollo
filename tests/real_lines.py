"""The made-up windows of the tests take only what the real one would. One took
any "scroll", also "scroll 5 5 down 3", which the real one refuses: the fault
showed only in the real Discord (2026-12-23)."""

from freefall.commands import Command, parse_line


def real(lines):
    for line in [lines] if isinstance(lines, str) else lines:
        found = parse_line(line, width=1920, height=1080)
        assert isinstance(found, Command), f"the real window refuses {line!r}: {found}"
    return lines

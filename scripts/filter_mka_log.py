#!/usr/bin/env python3
"""Filter repetitive Ninja and compiler warning spam from stdout while preserving errors and progress."""

import re
import sys

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mK]")
NINJA_RE = re.compile(r"^\s*\[\s*(\d+)%\s+(\d+)/(\d+)\]\s*(.*)$")
ERROR_RE = re.compile(
    r"(^FAILED:|fatal error:|:\s*error:|error:\s|ninja: build stopped|"
    r"soong .*failed|^\*\*\*\s|Killed|Out of memory|No space left on device|Traceback )"
)
WARNING_RE = re.compile(r":\s*warning:")


def filter_stream(in_stream, out_stream, step: int = 250) -> None:
    """Stream filtered build output from in_stream to out_stream without dropping errors."""
    last_pct = -1
    in_warning = False
    passthrough = False
    error_context = 0

    for raw_line in in_stream:
        clean = ANSI_RE.sub("", raw_line)

        if passthrough:
            out_stream.write(raw_line)
            out_stream.flush()
            continue

        if not WARNING_RE.search(clean) and ERROR_RE.search(clean):
            in_warning = False
            error_context = 60
            if clean.startswith("FAILED:") or "ninja: build stopped" in clean or ("soong" in clean and "failed" in clean):
                passthrough = True
            out_stream.write(raw_line)
            out_stream.flush()
            continue

        m = NINJA_RE.match(clean)
        if m:
            in_warning = False
            pct = int(m.group(1))
            cur = int(m.group(2))
            total = int(m.group(3))
            if error_context > 0 or pct != last_pct or cur == 1 or cur == total or cur % step == 0:
                last_pct = pct
                out_stream.write(raw_line)
                out_stream.flush()
                if error_context > 0:
                    error_context -= 1
            continue

        if clean.startswith(("====", "####", "Package Complete:", "==> ")):
            in_warning = False

        if error_context > 0:
            error_context -= 1
            out_stream.write(raw_line)
            out_stream.flush()
            continue

        if WARNING_RE.search(clean):
            in_warning = True
            continue

        if in_warning:
            continue

        out_stream.write(raw_line)
        out_stream.flush()


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    filter_stream(sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

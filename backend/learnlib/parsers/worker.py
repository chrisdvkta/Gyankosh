"""Child process of `parse_file`: reads one file and prints the result as JSON."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def main() -> None:
    path, suffix, memory_mb = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    # Keep the real stdout for the result; a library that prints must not corrupt it.
    result_fd = os.dup(1)
    os.dup2(2, 1)
    try:
        import resource

        limit = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    except (ImportError, ValueError, OSError):
        pass  # not available on Windows

    from learnlib.parsers import dump, parse_here
    from learnlib.parsers.base import ParseError, ParseOptions, UnreadableFont

    raw = json.loads(sys.stdin.buffer.read())
    options = ParseOptions(**{k: tuple(v) for k, v in raw.items()})
    try:
        output = dump(parse_here(path, suffix, options))
    except ParseError as error:
        output = json.dumps({"error": str(error), "font": isinstance(error, UnreadableFont)}).encode()
    except MemoryError:
        output = json.dumps({"error": "This file needs too much memory to read."}).encode()
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        output = json.dumps({"error": "The file could not be read. It may be damaged."}).encode()
    with os.fdopen(result_fd, "wb") as out:
        out.write(output)


if __name__ == "__main__":
    main()

"""Generate a standalone listening room using a local JSON manifest."""

import argparse
from pathlib import Path

from . import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Path to room.json")
    args = parser.parse_args()
    try:
        print(build(args.manifest))
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

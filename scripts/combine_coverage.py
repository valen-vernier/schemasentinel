#!/usr/bin/env python3
"""Combine unit and integration coverage data into one XML report."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from coverage import Coverage
from coverage.data import CoverageData

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
CONFIG_PATH = BACKEND_DIR / "pyproject.toml"


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Combine coverage data into XML")
    parser.add_argument("--unit", type=Path, required=True, help="Unit coverage data file")
    parser.add_argument("--integration", type=Path, required=True, help="Integration coverage data file")
    parser.add_argument("--output", type=Path, required=True, help="Combined coverage XML path")
    parser.add_argument(
        "--data-file",
        type=Path,
        default=BACKEND_DIR / ".coverage.combined",
        help="Path for the combined coverage data file",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """Merge coverage data and write the combined XML report."""
    args = parse_args(argv)
    for source in (args.unit, args.integration):
        if not source.is_file():
            raise SystemExit(f"Coverage data file not found: {source}")

    args.data_file.parent.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    combined = CoverageData(basename=str(args.data_file))
    combined.erase()
    for source in (args.unit, args.integration):
        source_data = CoverageData(basename=str(source))
        source_data.read()
        combined.update(source_data)
    combined.write()

    coverage = Coverage(config_file=str(CONFIG_PATH), data_file=str(args.data_file))
    coverage.load()
    percentage = coverage.xml_report(outfile=str(args.output))
    print(f"combined coverage: {percentage:.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""Compatibility entry point for checking tickets with powerball_results.py."""

import sys

from powerball_results import main


if __name__ == "__main__":
    raise SystemExit(main(["check", *sys.argv[1:]]))

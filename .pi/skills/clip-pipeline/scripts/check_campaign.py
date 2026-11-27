#!/usr/bin/env python3
"""Validate a campaign YAML. Requires PyYAML; run inside the container."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: check_campaign.py <campaign.yaml>")
        return 2
    path = Path(sys.argv[1])
    if not path.exists():
        print(f"not found: {path}")
        return 1
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    problems: list[str] = []
    if not data.get("name"):
        problems.append("name is required")
    min_d = data.get("min_duration")
    max_d = data.get("max_duration")
    target = data.get("target_duration")
    if min_d is not None and max_d is not None and max_d <= min_d:
        problems.append("max_duration must be greater than min_duration")
    if target is not None and min_d is not None and max_d is not None and not min_d <= target <= max_d:
        problems.append("target_duration must be within min/max")
    if problems:
        print("problems:")
        for problem in problems:
            print(f" - {problem}")
        return 1
    print(f"ok: {data.get('name')} — {min_d or 'default'}..{max_d or 'default'}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

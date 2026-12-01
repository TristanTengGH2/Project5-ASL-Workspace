#!/usr/bin/env python3
"""Turn extraction manifests of PopSign signs outside the supported vocabulary into unknown-class data.

Each unsupported sign is assigned to exactly one role (train, val or test) in
unknown-negative-signs.json, so the validation and test unknown clips come from signs the model
never saw during training. Only clips from the matching official PopSign split are kept, which
also keeps their signers separate from the other roles.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROLE_KEYS = {"train": "trainNegativeSigns", "val": "valNegativeSigns", "test": "testNegativeSigns"}


def sign_and_split(video: str) -> tuple[str, str]:
    parts = Path(video).parts
    split = next(part for part in parts if part in ("train", "val", "test"))
    return parts[-2], split


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path, help="Extraction manifest of unsupported-sign clips")
    parser.add_argument("--role", choices=sorted(ROLE_KEYS), required=True)
    parser.add_argument("--signs", type=Path, default=Path(__file__).with_name("unknown-negative-signs.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    assignment = json.loads(args.signs.read_text(encoding="utf-8"))
    roles = [set(assignment[key]) for key in ROLE_KEYS.values()]
    if any(roles[i] & roles[j] for i in range(3) for j in range(i + 1, 3)):
        raise ValueError("A sign is assigned to more than one role")
    allowed = set(assignment[ROLE_KEYS[args.role]])

    source = json.loads(args.manifest.read_text(encoding="utf-8"))
    kept = []
    for video in source["videos"]:
        sign, split = sign_and_split(video["video"])
        if sign in allowed and split == args.role:
            kept.append({**video, "split": args.role, "label": "unknown"})
    if not kept:
        raise ValueError("No clips matched the role; check the manifest and sign assignment")
    result = {key: value for key, value in source.items() if key not in ("videos", "failures")}
    result["videos"] = kept
    result["failures"] = [item for item in source.get("failures", []) if sign_and_split(item["video"])[0] in allowed]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    signs = sorted({sign_and_split(item["video"])[0] for item in kept})
    print(f"{args.role}: {len(kept)} unknown clips from {len(signs)} signs -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

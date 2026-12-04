#!/usr/bin/env python3
"""Evaluate a confidence-threshold rule for rejecting unseen signs on the shipped ensemble.

The ensemble averages the member softmax probabilities, as the browser model does. A scan is
accepted when its confidence score (top probability, or top minus second) reaches a threshold.

  validation  Sweep thresholds on validation signers (real supported signs plus unseen-sign
              negatives). Prints the operating points and writes a curve.
  test        Evaluate one chosen threshold once on the test split.

The negatives come from signs that are not in the vocabulary and are sign-disjoint across
train/val/test (see unknown-negative-signs.json), so the test stage measures unseen signs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from evaluate_unknown_rejection import auroc, confidence, load_model, operating_point
from train_temporal_model import drop_body_anchors, drop_v3_head_offsets, load_examples

DEFAULT_MEMBERS = [
    Path("training-artifacts/popsign-twenty-sign-plus30-gru-v3-hands-only/gru-model.pt"),
    *(
        Path(f"training-artifacts/popsign-twenty-sign-plus30-gru-v3-hands-only-seed{n}/gru-model.pt")
        for n in (1, 2, 3)
    ),
]
KNOWN = Path("training-artifacts/popsign-twenty-sign-plus30-v3-extraction/extraction-manifest.json")
NEGATIVES = {
    "val": Path("training-artifacts/neg-val-labeled.json"),
    "test": Path("training-artifacts/neg-test-labeled.json"),
}


def hands_only(features: np.ndarray) -> np.ndarray:
    """Same column selection the members were trained with (134 features per frame)."""
    return drop_body_anchors(drop_v3_head_offsets(features))


def split_examples(manifest_path: Path, split: str) -> list[dict]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return [e for e in load_examples(manifest) if e["split"] == split]


def ensemble_probabilities(members, examples: list[dict]) -> np.ndarray:
    """Mean of the member softmax outputs, one row per example."""
    total = None
    for model, _labels, mean, scale in members:
        batch = torch.from_numpy(np.stack([(hands_only(e["features"]) - mean) / scale for e in examples]))
        with torch.no_grad():
            probabilities = torch.softmax(model(batch), dim=1).numpy()
        total = probabilities if total is None else total + probabilities
    return total / len(members)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("validation", "test"), required=True)
    parser.add_argument("--score", choices=("top", "margin"), default="top")
    parser.add_argument("--threshold", type=float, help="Required for the test stage.")
    parser.add_argument("--output", type=Path, default=Path("training-artifacts/ensemble-unknown-rejection"))
    args = parser.parse_args()
    if (args.stage == "test") != (args.threshold is not None):
        parser.error("--threshold is required for the test stage and not allowed for validation")

    members = [load_model(path) for path in DEFAULT_MEMBERS]
    labels = members[0][1]
    split = "val" if args.stage == "validation" else "test"
    known = split_examples(KNOWN, split)
    unseen = split_examples(NEGATIVES[split], split)
    known_prob = ensemble_probabilities(members, known)
    unseen_prob = ensemble_probabilities(members, unseen)
    known_score = confidence(known_prob, args.score)
    unseen_score = confidence(unseen_prob, args.score)
    known_correct = np.array([labels[i] == e["label"] for i, e in zip(known_prob.argmax(axis=1), known)])

    report = {
        "stage": args.stage,
        "score": args.score,
        "knownExamples": len(known),
        "unseenExamples": len(unseen),
        "closedSetTop1": float(known_correct.mean()),
        "separationAuroc": auroc(known_score, unseen_score),
    }
    if args.stage == "validation":
        report["curve"] = [
            operating_point(t, known_score, known_correct, unseen_score) for t in np.round(np.arange(0, 1, 0.01), 2)
        ]
        rows = [p for p in report["curve"] if round(p["threshold"] * 100) % 10 == 0]
    else:
        report["result"] = operating_point(args.threshold, known_score, known_correct, unseen_score)
        rows = [report["result"]]

    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / f"{args.stage}-{args.score}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"{args.stage}/{args.score}: {len(known)} known, {len(unseen)} unseen; "
        f"closed-set top-1 {known_correct.mean():.1%}; AUROC {report['separationAuroc']:.3f}"
    )
    print("threshold | known kept | correct among kept | unseen let through | unseen rejected")
    for r in rows:
        acc = "n/a" if r["accuracyAmongAcceptedKnown"] is None else f"{r['accuracyAmongAcceptedKnown']:.1%}"
        print(
            f"   {r['threshold']:.2f}   |   {r['knownAcceptedRate']:.1%}   |   {acc}   |"
            f"   {r['unknownAcceptedRate']:.1%}   |   {r['unknownRejectedRate']:.1%}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

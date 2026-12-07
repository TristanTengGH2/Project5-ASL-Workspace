#!/usr/bin/env python3
"""Train one compact GRU feasibility model on versioned landmark sequences."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from landmark_contract_v2 import HAND_FEATURES as V2_HAND_FEATURES
from landmark_contract_v3 import HAND_FEATURES as V3_HAND_FEATURES
from torch import nn
from torch.utils.data import DataLoader, TensorDataset


DEFAULT_MANIFEST = Path(
    "training-artifacts/phase2-five-sign-large-extraction/extraction-manifest.json"
)
DEFAULT_OUTPUT = Path("training-artifacts/phase2-five-sign-gru")
# Per-contract feature layout: path of the contract file, and the width of the hand
# block (both hands) at the start of each frame; the rest of the frame is body anchors.
CONTRACTS = {
    1: {"path": Path("training/landmark-contract.v1.json"), "hand_width": 136},
    2: {"path": Path("training/landmark-contract.v2.json"), "hand_width": 2 * V2_HAND_FEATURES},
    3: {"path": Path("training/landmark-contract.v3.json"), "hand_width": 2 * V3_HAND_FEATURES},
}
SPLITS = {"train", "val", "test"}
# Contract v3 stores each hand's wrist-to-nose x/y offset at these indexes within its
# hand block. Dropping them isolates v3's aspect correction from the head offsets.
V3_HEAD_OFFSET_INDEXES = (66, 67)
BODY_BLOCK_WIDTH = 11 * 3


def drop_v3_head_offsets(features: np.ndarray) -> np.ndarray:
    columns = [
        block * V3_HAND_FEATURES + index
        for block in (0, 1)
        for index in V3_HEAD_OFFSET_INDEXES
    ]
    return np.delete(features, columns, axis=-1)


def drop_body_anchors(features: np.ndarray) -> np.ndarray:
    """Remove the upper-body anchor block (the last 33 columns of the 167-wide frame).

    The anchors carry head, ear, mouth and elbow position relative to the shoulders, which
    a live webcam setup shifts without any change in the sign. Shoulder anchors are
    constant by construction, so the whole block is removed.
    """
    return features[..., :-BODY_BLOCK_WIDTH]


def augment_batch(
    batch: torch.Tensor, noise: float, warp: float, generator: torch.Generator
) -> torch.Tensor:
    """Training-time augmentation on standardized sequences (batch, frames, features).

    Time warp resamples each sequence at a random speed (1 +/- warp) by linear interpolation,
    imitating signers who sign faster or slower; noise adds small Gaussian jitter to every value,
    imitating tracker error. Both are off by default so earlier runs stay reproducible.
    """
    if warp > 0:
        count, frames, _ = batch.shape
        speed = 1.0 + warp * (2 * torch.rand(count, 1, generator=generator) - 1)
        position = (torch.arange(frames, dtype=torch.float32)[None, :] * speed).clamp(0, frames - 1)
        lower = position.floor().long()
        upper = (lower + 1).clamp(max=frames - 1)
        weight = (position - lower.float())[:, :, None]
        rows = torch.arange(count)[:, None]
        batch = batch[rows, lower] * (1 - weight) + batch[rows, upper] * weight
    if noise > 0:
        batch = batch + noise * torch.randn(batch.shape, generator=generator)
    return batch


class SequenceGRU(nn.Module):
    def __init__(self, input_size: int, hidden_size: int, class_count: int, dropout: float):
        super().__init__()
        self.gru = nn.GRU(
            input_size=input_size,
            hidden_size=hidden_size,
            batch_first=True,
            bidirectional=True,
        )
        self.classifier = nn.Sequential(
            nn.Dropout(dropout),
            nn.Linear(hidden_size * 2, class_count),
        )

    def forward(self, sequence: torch.Tensor) -> torch.Tensor:
        _, hidden = self.gru(sequence)
        summary = torch.cat((hidden[-2], hidden[-1]), dim=1)
        return self.classifier(summary)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def split_and_label(video_path: str) -> tuple[str, str]:
    parts = Path(video_path).parts
    for index, part in enumerate(parts):
        if part in SPLITS and index + 1 < len(parts):
            return part, parts[index + 1]
    raise ValueError(f"Could not derive split and label from {video_path}")


def load_examples(manifest: dict) -> list[dict]:
    examples = []
    for item in manifest["videos"]:
        split, label = (
            (item["split"], item["label"])
            if "split" in item and "label" in item
            else split_and_label(item["video"])
        )
        with np.load(item["tensor"]) as archive:
            features = archive["features"].astype(np.float32)
        examples.append(
            {
                "split": split,
                "label": label,
                "video": item["video"],
                "features": features,
            }
        )
    return examples


def standardizer(train: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    frames = train.reshape(-1, train.shape[-1])
    mean = frames.mean(axis=0).astype(np.float32)
    scale = frames.std(axis=0).astype(np.float32)
    scale[scale < 1e-5] = 1.0
    return mean, scale


def tensors_for_split(
    examples: list[dict], split: str, labels: list[str], mean: np.ndarray, scale: np.ndarray
) -> tuple[torch.Tensor, torch.Tensor, list[str]]:
    selected = [example for example in examples if example["split"] == split]
    features = np.stack([(example["features"] - mean) / scale for example in selected])
    targets = np.array([labels.index(example["label"]) for example in selected], dtype=np.int64)
    return torch.from_numpy(features), torch.from_numpy(targets), [item["video"] for item in selected]


def evaluate(
    model: nn.Module,
    features: torch.Tensor,
    targets: torch.Tensor,
    videos: list[str],
    labels: list[str],
    loss_function: nn.Module,
) -> dict:
    model.eval()
    with torch.no_grad():
        logits = model(features)
        loss = float(loss_function(logits, targets).item())
        probabilities = torch.softmax(logits, dim=1)
        rankings = torch.argsort(probabilities, dim=1, descending=True)
    predictions = rankings[:, 0]
    correct = int((predictions == targets).sum().item())
    rows = []
    for index, video in enumerate(videos):
        ranking = [labels[value] for value in rankings[index].tolist()]
        rows.append(
            {
                "video": video,
                "expected": labels[int(targets[index])],
                "predicted": labels[int(predictions[index])],
                "ranking": ranking,
                "probabilities": {
                    label: float(probabilities[index, label_index])
                    for label_index, label in enumerate(labels)
                },
            }
        )
    confusion = {
        expected: {
            predicted: sum(
                row["expected"] == expected and row["predicted"] == predicted for row in rows
            )
            for predicted in labels
        }
        for expected in labels
    }
    return {
        "loss": loss,
        "examples": len(rows),
        "top1Accuracy": correct / len(rows),
        "top3Accuracy": sum(row["expected"] in row["ranking"][:3] for row in rows) / len(rows),
        "top5Accuracy": sum(row["expected"] in row["ranking"][:5] for row in rows) / len(rows),
        "confusion": confusion,
        "predictions": rows,
    }


UNKNOWN_LABEL = "unknown"


def synthetic_unknown_examples(examples: list[dict], hand_width: int, count: int) -> list[dict]:
    """Non-signing training sequences labelled unknown.

    Four kinds, built from real training sequences: all-zero idle, the signing hand lost,
    the signing hand lost on every other frame, and one frame held still. The generator seed
    is fixed (not --seed) so every ensemble member trains on identical examples and therefore
    shares one standardizer.
    """
    rng = np.random.RandomState(7)
    source = [item for item in examples if item["split"] == "train" and item["label"] != UNKNOWN_LABEL]
    kinds = ("idle", "hands-lost", "alternating-loss", "held-still")
    made = []
    for kind in kinds:
        for index in range(count // len(kinds)):
            features = source[rng.randint(len(source))]["features"].copy()
            if kind == "idle":
                features[:] = 0
            elif kind == "hands-lost":
                features[:, :hand_width] = 0
            elif kind == "alternating-loss":
                features[::2, :hand_width] = 0
            else:
                frame = features[rng.randint(len(features) // 4, 3 * len(features) // 4)].copy()
                features = np.tile(frame, (len(features), 1))
            made.append({"split": "train", "label": UNKNOWN_LABEL, "video": f"synthetic:{kind}:{index}", "features": features.astype(np.float32)})
    return made


def synthetic_negative_results(
    model: nn.Module,
    mean: np.ndarray,
    scale: np.ndarray,
    reference: np.ndarray,
    labels: list[str],
    hand_width: int,
) -> dict:
    missing_frame = (np.zeros_like(mean) - mean) / scale
    inputs = {
        "all-zero-idle": np.tile(missing_frame, (reference.shape[0], 1)),
        "pose-only-missing-hands": reference.copy(),
        "alternating-hand-loss": reference.copy(),
    }
    inputs["pose-only-missing-hands"][:, :hand_width] = missing_frame[:hand_width]
    inputs["alternating-hand-loss"][::2, :hand_width] = missing_frame[:hand_width]
    batch = torch.from_numpy(np.stack(list(inputs.values())).astype(np.float32))
    model.eval()
    with torch.no_grad():
        probabilities = torch.softmax(model(batch), dim=1)
    results = {}
    for index, name in enumerate(inputs):
        best = int(torch.argmax(probabilities[index]).item())
        results[name] = {
            "predicted": labels[best],
            "confidence": float(probabilities[index, best]),
            "probabilities": probabilities[index].tolist(),
            # With an unknown class the model rejects by predicting it; without one nothing is rejected.
            "rejected": UNKNOWN_LABEL in labels and labels[best] == UNKNOWN_LABEL,
            "note": "Rejected means the model predicted the unknown class."
            if UNKNOWN_LABEL in labels
            else "This model has no unknown class, so nothing is rejected.",
        }
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=20261109)
    parser.add_argument("--hidden-size", type=int, default=48)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--weight-decay", type=float, default=0.0001)
    parser.add_argument("--max-epochs", type=int, default=300)
    parser.add_argument("--patience", type=int, default=35)
    parser.add_argument("--target-accuracy", type=float, default=0.70)
    parser.add_argument("--augment-noise", type=float, default=0.0, help="Std of Gaussian jitter on standardized features")
    parser.add_argument("--augment-warp", type=float, default=0.0, help="Random time-speed change, for example 0.15 for +/-15%%")
    parser.add_argument(
        "--drop-head-offsets",
        action="store_true",
        help="Contract v3 only: remove the wrist-to-nose offsets (167 features per frame).",
    )
    parser.add_argument(
        "--drop-body-anchors",
        action="store_true",
        help="Remove the upper-body anchor block; requires --drop-head-offsets (134 features).",
    )
    parser.add_argument(
        "--synthetic-unknown",
        type=int,
        default=0,
        help="Add this many synthetic non-signing training sequences labelled unknown (needs real unknown clips too).",
    )
    args = parser.parse_args()
    if args.drop_body_anchors and not args.drop_head_offsets:
        parser.error("--drop-body-anchors requires --drop-head-offsets")

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    contract = CONTRACTS[int(manifest["contractVersion"])]
    current_contract_hash = sha256(contract["path"])
    if manifest["contractSha256"] != current_contract_hash:
        raise RuntimeError("Extraction manifest does not match the current landmark contract")
    examples = load_examples(manifest)
    hand_width = contract["hand_width"]
    if args.drop_head_offsets:
        if int(manifest["contractVersion"]) != 3:
            raise RuntimeError("--drop-head-offsets applies only to contract v3 manifests")
        for example in examples:
            example["features"] = drop_v3_head_offsets(example["features"])
        hand_width -= 2 * len(V3_HEAD_OFFSET_INDEXES)
        if args.drop_body_anchors:
            for example in examples:
                example["features"] = drop_body_anchors(example["features"])
    if args.synthetic_unknown:
        examples.extend(synthetic_unknown_examples(examples, hand_width, args.synthetic_unknown))
    labels = sorted({example["label"] for example in examples if example["split"] == "train"})
    if len(labels) < 2:
        raise RuntimeError("At least two classes are required")
    for split in SPLITS:
        split_labels = {example["label"] for example in examples if example["split"] == split}
        if split_labels != set(labels):
            raise RuntimeError(f"{split} labels do not match training labels")

    raw_train = np.stack(
        [example["features"] for example in examples if example["split"] == "train"]
    )
    mean, scale = standardizer(raw_train)
    split_tensors = {
        split: tensors_for_split(examples, split, labels, mean, scale)
        for split in ("train", "val", "test")
    }
    train_features, train_targets, _ = split_tensors["train"]
    train_loader = DataLoader(
        TensorDataset(train_features, train_targets),
        batch_size=args.batch_size,
        shuffle=True,
        generator=torch.Generator().manual_seed(args.seed),
    )

    augment_generator = torch.Generator().manual_seed(args.seed + 1)
    model = SequenceGRU(train_features.shape[2], args.hidden_size, len(labels), args.dropout)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.learning_rate, weight_decay=args.weight_decay
    )
    loss_function = nn.CrossEntropyLoss()
    best_state = None
    best_epoch = 0
    best_validation_loss = float("inf")
    epochs_without_improvement = 0
    history = []
    for epoch in range(1, args.max_epochs + 1):
        model.train()
        epoch_loss = 0.0
        for batch_features, batch_targets in train_loader:
            batch_features = augment_batch(
                batch_features, args.augment_noise, args.augment_warp, augment_generator
            )
            optimizer.zero_grad()
            loss = loss_function(model(batch_features), batch_targets)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            epoch_loss += float(loss.item()) * len(batch_targets)
        epoch_loss /= len(train_features)
        validation = evaluate(
            model,
            *split_tensors["val"],
            labels,
            loss_function,
        )
        history.append(
            {
                "epoch": epoch,
                "trainLoss": epoch_loss,
                "validationLoss": validation["loss"],
                "validationTop1": validation["top1Accuracy"],
            }
        )
        if validation["loss"] < best_validation_loss - 1e-5:
            best_validation_loss = validation["loss"]
            best_epoch = epoch
            best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
        if epoch == 1 or epoch % 20 == 0:
            print(
                f"epoch {epoch:3}: train loss {epoch_loss:.4f}; "
                f"val loss {validation['loss']:.4f}; val top-1 {validation['top1Accuracy']:.1%}",
                flush=True,
            )
        if epochs_without_improvement >= args.patience:
            break
    if best_state is None:
        raise RuntimeError("Training did not produce a model state")
    model.load_state_dict(best_state)

    validation = evaluate(model, *split_tensors["val"], labels, loss_function)
    test = evaluate(model, *split_tensors["test"], labels, loss_function)
    reference = ((raw_train[0] - mean) / scale).astype(np.float32)
    negatives = synthetic_negative_results(
        model, mean, scale, reference, labels, hand_width
    )
    target_passed = test["top1Accuracy"] >= args.target_accuracy
    negative_rejection_passed = all(item["rejected"] for item in negatives.values())
    export_ready = target_passed and negative_rejection_passed

    args.output.mkdir(parents=True, exist_ok=True)
    model_path = args.output / "gru-model.pt"
    torch.save(
        {
            "stateDict": model.state_dict(),
            "labels": labels,
            "mean": mean,
            "scale": scale,
            "inputShape": list(train_features.shape[1:]),
            "hiddenSize": args.hidden_size,
        },
        model_path,
    )
    split_counts = {
        split: dict(Counter(example["label"] for example in examples if example["split"] == split))
        for split in ("train", "val", "test")
    }
    report = {
        "status": "pass" if export_ready else "not-ready",
        "architecture": "one-layer-bidirectional-gru",
        "seed": args.seed,
        "contractVersion": manifest["contractVersion"],
        "contractSha256": manifest["contractSha256"],
        "dropHeadOffsets": args.drop_head_offsets,
        "augmentation": {"noise": args.augment_noise, "warp": args.augment_warp},
        "dropBodyAnchors": args.drop_body_anchors,
        "sourceDataset": manifest.get("sourceDataset", {"name": "PopSign ASL v1.0"}),
        "splitCounts": split_counts,
        "configuration": {
            "hiddenSize": args.hidden_size,
            "dropout": args.dropout,
            "batchSize": args.batch_size,
            "learningRate": args.learning_rate,
            "weightDecay": args.weight_decay,
            "maxEpochs": args.max_epochs,
            "patience": args.patience,
        },
        "bestEpoch": best_epoch,
        "epochsRun": len(history),
        "history": history,
        "validation": validation,
        "test": test,
        "syntheticNegativeBehavior": negatives,
        "gate": {
            "targetTop1Accuracy": args.target_accuracy,
            "accuracyPassed": target_passed,
            "negativeRejectionPassed": negative_rejection_passed,
            "exportReady": export_ready,
        },
        "model": {
            "path": str(model_path),
            "bytes": model_path.stat().st_size,
            "browserExportAttempted": False,
            "reason": None if export_ready else "Accuracy and unknown-rejection gates must both pass.",
        },
    }
    report_path = args.output / "evaluation.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Best epoch: {best_epoch}; epochs run: {len(history)}")
    print(f"Validation top-1: {validation['top1Accuracy']:.1%}")
    print(f"Test top-1: {test['top1Accuracy']:.1%}")
    print(f"Test confusion: {test['confusion']}")
    print(f"Accuracy gate ({args.target_accuracy:.0%}): {'pass' if target_passed else 'fail'}")
    print("Unknown rejection: fail (not implemented in Phase 2)")
    print(f"Browser export: {'ready' if export_ready else 'not attempted'}")
    print(f"Report: {report_path}")
    print(f"Model: {model_path} ({model_path.stat().st_size / 1000:.1f} kB)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)

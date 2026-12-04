# Handshape

Handshape is a webcam tool for looking up one isolated American Sign Language (ASL) sign at a time. Sign into the camera and it suggests ranked possible matches from a 20-sign vocabulary, then shows a skeleton "How to sign" reference with plain-language facts (handshape, location, movement) for each sign. Everything runs in the browser; video is not uploaded or stored.

Live site: https://tristantenggh2.github.io/Project5-ASL-Workspace/

## Status and honest limits

- Vocabulary: 20 signs. Recognition tracks the signing hand only, so some two-handed signs look alike (book and boat).
- On test videos from signers the model never saw, the four-model ensemble got the right sign first in 83 of 100 browser replays and in the top three in 95 of 100. Live webcam results can differ.
- Results above a 0.70 top-probability cutoff read "Likely match"; lower ones read "No close match". Across test clips, the cutoff kept 77% of real signs (94.8% correct among them) and withheld 58% of signs outside the vocabulary. Candidates are always shown.
- Details, evidence and decisions: `plan.md`, `spec.md`, `research.md`, `failure-list.md`.

## Run locally

Requires Node. From `app/`:

```
npm install
npm run fetch-assets   # downloads MediaPipe models and the WASM runtime (git-ignored)
npm run dev            # open the printed localhost URL
```

`npm test` runs the unit tests; `npm run validate:catalog` checks the sign catalog; `npm run build` prepares the catalog, type-checks and builds. `training/README.md` explains the training pipeline.

## Data and credits

- Training clips: PopSign v1.0 (CC BY 4.0).
- Sign facts: ASL-LEX 2.0 (CC BY 4.0).
- Hand tracking: Google MediaPipe (Apache 2.0).
- Model runtime: ONNX Runtime Web.

The app has no accounts, server or analytics. Downloaded datasets, extracted landmarks and training artifacts are not in this repository.

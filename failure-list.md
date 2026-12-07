# Twenty-sign failure list (2026-11-30)

Source: headless-Chrome replay of the real browser pipeline over PopSign clips, 100 test + 100 val (signer-disjoint). Val was also used to pick the checkpoint, so val numbers are slightly optimistic. Raw data: `training-artifacts/browser-replay/twenty-sign-{test,val}.json` (git-ignored).

Result: test 77/100 top-1 (90 top-3); val 71/100 scored (8 clips hung and were not scored). 148 of 192 scored clips right (77%).

## Failing signs (two splits, 10 clips each, scored clips only)

| Sign | Hands | Result | Main wrong answers | Notes |
|---|---|---|---|---|
| book | two | 4/10 | boat (4), another, bedroom | Known look-alike with boat from one hand (ASL-LEX rule). |
| all | two | 5/9 | boat (2), better, apple | boat/another/apple are absorbing it. |
| blue | one | 5/10 | book (2), cloud, boat, cat | One-handed, so not a second-hand issue; weak on its own. |
| better | one | 6/10 | another (4) | Systematic: `another` absorbs `better`. |
| cat | varies | 5/9 | blue, book | ASL-LEX says forms vary; weakest sign by split. |
| another | unknown | 8/10 | boat, better | Reverse of the `better` confusion; also a sink for wrong answers. |
| bedroom | two | 7/9 | book, cat | |
| apple | one | 7/9 | because, animal | |
| chocolate | two | 6/6 scored | none | 4 val clips hung (see below), so the val result is unknown. |

Fine in both splits: aunt, awake, boy (4/5 val), bye (4/5 test), closet, cloud (flipped: 2/5 test, 5/5 val), cow, animal, can, boat, because. `cloud`, `closet` and `bye` swing between splits, so those results are noisy at 5 clips each.

## Odd behavior, ranked by how much it matters

1. **`another` and `boat` are attractor classes.** `another` takes wrong answers from better, animal, because, boat; `boat` takes book, all, another. When the model is unsure it falls back to these. Candidate fix: check if they have broad training clips or loose tracking (train data audit), or add unknown rejection.
2. **Two-handed look-alikes (book/boat, all/boat, can/boat).** Training clips show one hand, so the model can't use the second hand. Signs: 76% top-1 for two-handed (94 clips) against 81% for one-handed (79 clips). The gap is modest, so the second hand is not the whole story.
3. **Low-confidence guesses.** Wrong answers average 0.67 confidence, right ones 0.89. A threshold would catch many wrong ones, but the model has no unknown rejection yet and the 70% gate failed export on this.
4. **Dropped tracking.** Wrong clips average 77 tracked frames, right ones 86. No clip fell under 30 frames, so it is a mild effect.
5. **Left vs right hand.** Left-dominant 79%, right-dominant 76%. Mirroring works; no gap.
6. **Replay harness hangs.** 8 of 100 val clips hit the 90 s timeout (all, apple, bedroom, cat, and 4 consecutive chocolate clips). Test split had none. The 4 consecutive chocolate hangs suggest the page did not recover after one reload, or those files stall the decoder. Cause still open (see the book/all audit below: not clip length); the timeout guard I added to `app/scripts/replay-videos.mjs` keeps the run moving.

## Not covered yet

- Real webcam behavior of the second hand (needs the fluent-signer recordings for 10 two-handed signs).
- Letters, unknown-sign rejection, and the 20-30 word target (20 now).

## Audit: `another` and `boat` as attractors (2026-11-30)

Evidence (offline, val+test, 10 clips per sign):
- `boat` predicted 17 times, 9 correct (precision 53%); `another` predicted 15 times, 7 correct (47%). Every other sign is predicted 7-11 times.
- Training data is balanced and not odd: 19-20 clips per sign, similar tracking quality (dominant-hand rate 0.83-0.90 for every sign). `another` has the shortest active window (about 34 frames, others 38-66); `boat` has the highest handshape variability (0.58, joint highest with `all`; the median sign is 0.33), consistent with a two-handed sign seen through one hand.
- Retraining with 3 other seeds: `boat` stayed over-predicted in 2 of 3 (19 and 17 predictions); `another` was over-predicted in 1 of 3 (13). Test accuracy ranges 0.71-0.74 across seeds, so differences of a few clips are noise.
- Per-class logit bias fitted on val (to equalize predicted counts) did not help on test: 0.74 to 0.66, 0.71 to 0.71, 0.72 to 0.68, 0.72 to 0.71. Dropped.
- Averaging the four models' probabilities (ensemble) gave val 0.81 and test 0.77, against 0.74 and 0.74 for the shipped model. `book` stayed 2/5 and `all` 3/5.

Conclusion: `boat` over-prediction is data-driven and persistent; `another` is partly seed noise. No cheap calibration fix. A 4-model ensemble is the only thing that helped (+3 points test), at four times the model size.

## Audit: `book` and `all`

- `book` misses go to `boat` (4 of 10), consistent with the ASL-LEX look-alike rule (decision B: warn, not fix). The other misses had poor tracking (9 active frames, 0.56 hand presence) or went to `bedroom`/`another`.
- `all` misses scatter across `boat`, `better`, `apple`; no single look-alike. One miss had almost no wrist motion (path 0.58 against 1.2-3.5 for the others), so the signer may be barely moving.
- Neither fails more on left-dominant clips or on a particular video size.
- Clip length is not the cause: 22 long clips (120 fps, 185-339 frames) scored 17/22 right, the same rate as short clips. 3 of the 8 harness hangs were these long clips; the other 5 were short 30 fps clips (4 consecutive `chocolate`), so the hang is a decode or page-recovery problem, not length.

## Ensemble result in the browser (2026-11-30)

Four-model ensemble, 100 test clips: 75/100 top-1 (single model: 77/100). Two `chocolate` clips hung in the harness and count as wrong; on the 98 scored clips both models get 75/98 (ensemble fixed 4, broke 4). `chocolate` clips now hang in the test split as well as val, so the hang follows that sign's videos, not the split. The ensemble is exported as the app model because it is better offline (val 0.81, test 0.77); there is no browser gain to claim.

## After 50 clips per sign (2026-11-30)

Browser replay of the 100 test clips with the new four-model ensemble: 83/100 top-1, 95/100 top-3 (previous: 77, 90). Remaining misses: `book` 2/5 (all to `boat`, the known one-hand look-alike), `can` 3/5 (to `boat`, `apple`), `cat` 3/5 (to `blue`, `book`), `cloud` 3/5 (to `cat`, `chocolate`). The `another` and `boat` attractor effect shrank: `boat` is now 5/5 and `another` 4/5. Every other sign scores 4/5 or 5/5. The harness hangs did not recur this run.

## Dec 7 recheck of the shipped ensemble

Replayed the 100 test clips again in the browser harness after the threshold and text changes: 95 clips finished and all 95 gave the same top-1 label as the Nov 30 run (78/95 correct both times). The harness hung at clip 96–97 and had to be stopped, so the last clips were not rechecked. The hang is the open harness problem listed above (cause unknown); it is a test-tool issue, not seen in the app.

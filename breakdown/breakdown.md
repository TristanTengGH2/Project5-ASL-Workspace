<img src="logo.png" alt="Handshape logo: an open hand outline with coral points on the fingertips and palm" width="120">

# Handshape

**Tristan Teng**
AET 330T AI Explorations, Fall 2026
December 7, 2026

Try it: https://tristantenggh2.github.io/Project5-ASL-Workspace/
Repository: https://github.com/TristanTengGH2/Project5-ASL-Workspace

![The How to sign guide for the sign apple, showing its facts and two hand diagrams](how-to-sign.png)

*The "How to sign" guide for* apple*: facts from ASL-LEX and drawings of where the hand moves and its shape.*

## Overview

Handshape is a free web app for looking up one American Sign Language (ASL) sign at a time. You show a sign to your webcam and it suggests ranked possible matches from 20 signs, each with a score and a plain label (*Likely match* or *No close match*), then shows how the sign is made. It is for hearing family, friends and classmates learning ASL to talk with Deaf signers. I built it because of my friend's sister, who is deaf. I have seen how limited communication can be for people without easy access to ASL, or to someone who can check that they are signing it correctly. I wanted an easier way to look up a sign you have seen but do not know, since you cannot search for a sign the way you search for a word, and to check one you have practiced. It is a learning aid, not a replacement for interpreters, and your video never leaves your browser.

## Goals

**Experience goals (from the pitch):** honest and low-pressure. The user sees their hands tracked, reads ranked results with their uncertainty, always sees the supported vocabulary, and a tracking problem never reads as a signing mistake.

**Technical goals (from the pitch):** two-hand webcam tracking in the browser, processed locally; a sequence model trained on a verified, licensed dataset; measured accuracy on unseen signers; "unknown" handling; and acceptable latency.

**How they changed:**

- Recognition ended up using the signing hand only (see Key decisions). Two-hand tracking still runs, but the model does not use the second hand.
- "Unknown handling" became a confidence cutoff, not a separate "unknown" category.
- Learn mode, saved attempts, uploads and an LLM re-ranker stayed stretch goals and were not built.

## Starting point and tech stack

I started from the course's project template, which supplied the working documents and rules for working with an AI Agent. The app, the training pipeline and the data work were all built from scratch on top of it. As the project went on it slowly went off the rails, and the live hand tracking felt slow in real time.

| Part | Choice | Why |
|---|---|---|
| Hand tracking | Google MediaPipe (Apache 2.0), in the browser | Runs locally, so no video is uploaded |
| Sign data | PopSign v1.0 (CC BY 4.0) | Licensed, sign-labelled videos from many signers, usable for held-out-signer testing |
| Sign facts | ASL-LEX 2.0 (CC BY 4.0) | Handshape, location and movement facts for the "How to sign" guide and filters |
| Model | Small bidirectional GRU, four trained and averaged, exported to ONNX | Under 1 MB, fast enough to run in the browser |
| App | TypeScript + Vite, ONNX Runtime Web | Static site, no server |
| Hosting | GitHub Pages | Free and public |
| AI tools | Claude Code (Agent) | Investigation, building, testing and reporting, under rules in `AGENTS.md` |

## Design

The interface is a calm, high-contrast dark page with large readable type and the camera view as the focus. The camera view shows what the system can see (hand boxes, joints and lines). The "How to sign" guide uses color-coded fingers, a path view of the hand's movement, start/end markers and plain-language facts, and can be filtered by hands, location and movement.

![The Handshape home screen](app-screenshot.png)

*The home screen before the camera starts.*

Accessibility was part of the design: the dialogs are native `<dialog>` elements, the whole app works from the keyboard, and an automated axe-core scan found no violations on the main page or either dialog. The logo is an open hand with dots at the fingertips and palm. I drew it as a hand because that is the subject, and the dots are there to show how the tracking nodes work: the app follows points on your hand, not your face or your video.

## How the system works

![Diagram: webcam to hand tracking to motion as numbers to four small models to ranked guesses, with a sign catalog supplying names and facts, all inside the browser](architecture.png)

1. The webcam feeds MediaPipe, which finds the hands in each frame.
2. When you press **Scan a sign**, the app waits for your hand, counts down, and records one sign. It turns the recording into a fixed block of 48 frames of 134 numbers describing hand shape and motion. Mirroring makes left-handed and right-handed signing look the same.
3. Four small models each give a probability for each of the 20 signs; the app averages them and ranks the signs.
4. A top score of at least 0.70 shows *Likely match*; lower shows *No close match*. The ranked list is always shown.
5. The catalog supplies each sign's name, facts and drawing.

**Kept lean:** no server, no accounts, no analytics; one contract file defines the features so browser and training code agree; the recognizer is under 1 MB; experiments that did not ship (for example the "unknown" category) are recorded but not in the app.

## Process and key decisions

Phases: pitch and approval, tracking and a first model (Phase 2), a working browser model (Phase 3), lookup guide, filters, accessibility and deployment (Phase 4), then polish and showcase (Phase 5).

**1. Which features the model sees.** *Alternatives:* use body and head position too, or hands only. *Chose:* hands only (134 features). *Why:* a live webcam moves your head and shoulders relative to the training videos, and hands-only raised validation accuracy on the 10-sign test from 66% to 74% at the same test result (80%).

**2. Ignore the second hand.** *Alternatives:* feed in both hands, or blank the second. *Chose:* blank it. *Why:* PopSign signers hold the phone, so the second hand almost never appears in training clips (at most 1 of 20 clips per sign); a live webcam shows an idle second hand, which confused the model (`awake`). *Cost:* two-handed signs such as `book` are mistaken for `boat` (book right 2 of 5 in tests). Fixing it needs two-handed recordings from a fluent signer, which are deferred.

**3. Handling signs it does not know.** *Alternatives:* retrain with an "unknown" category, or label low-confidence results. *Chose:* a 0.70 confidence cutoff. *Why:* on signs the model never saw, the unknown category caught 42% and dropped real-sign accuracy to 74% (from 82%); the cutoff withheld 58% and kept 77% of real signs at 94.8% accuracy. I measured both and did not ship the first.

**4. More data and an ensemble before more tricks.** *Alternatives:* augmentation, a bigger model, or more clips. *Chose:* more PopSign clips (about 50 per sign) and four models averaged. *Why:* more clips took validation from 74% to 86% and the browser replay from 77 to 83 out of 100 with the ensemble; augmentation (time warp and noise) gave 81 to 83%, within noise, and going from about 50 to about 80 clips per sign added at most 2 points, so I stopped there.

**5. Skip ASL Citizen.** *Alternatives:* use a larger dataset. *Chose:* not to use it. *Why:* its license is non-commercial research only, with no redistribution and no statement about trained models; my email asking Microsoft bounced, so I used nothing from it.

**Scope cuts:** Learn mode and uploads; recordings for the ten two-handed "How to sign" references (the guide shows only the signing hand for those, with a drawn mirrored second hand for four of them).

**Correcting the Agent:** the Agent first proposed deleting the Phase 3 worker prototype as abandoned. When I asked what that meant, it checked the plan and found the prototype was the tested design for keeping tracking from freezing the page, so we kept it. Other corrections: an unverified author name the Agent wrote in the About dialog was removed, and the Agent's claim that failures were length-related was tested and refuted.

## Testing and results

- **Clips:** the shipped model was built from 1,193 PopSign clips (993 to train, 100 to tune, 100 to test on signers it never saw). In total 2,364 different PopSign clips were downloaded across all experiments, plus 268 clips of signs outside the vocabulary for the unknown-sign tests.
- **Accuracy on unseen signers:** in a headless-browser replay of the real pipeline over 100 test clips (20 signs, 5 each, signers not in training), the right sign was first **83 of 100** times and in the top three **95 of 100**. A recheck on Dec 7 matched the earlier labels on all 95 clips that finished (the test harness hung near the end, a tool problem, not an app problem).
- **Honest limits:** these are recorded clips, not live webcams; live results can differ. Weak signs: `book` 2/5, and `can`, `cat`, `cloud` 3/5 (see `failure-list.md`).
- **Unseen signs:** 58% withheld, 42% still get a *Likely match*.
- **Accessibility:** axe-core, 0 violations (main page and both dialogs); keyboard-only walkthrough passed; contrast computed by hand. Not yet tested with a screen reader.
- **Peer review:** no one else has tried it, so there is no outside review; I was the only tester. Using it myself, it worked well, and it also gave some wrong guesses. My own live tests drove real changes: after `awake` and `apple` were misread on my webcam, I blanked the second hand and removed the face and body-position features from the model, and I added the mirrored second hand and the filters to the guide.
- **Against the goals:** partly met. The core lookup works and is honest about its limits for 20 signs, and it runs privately in the browser. It falls short on two-handed signs, on recognizing signs it does not know (partial), and on real-time tracking speed, and none of the stretch goals were built.

## Reflection

Working with an AI Agent worked really well overall. The biggest limit was not the Agent but my plan: on the UT free plan I hit the credit limit a lot, which slowed the work and forced me to choose carefully what to spend credits on.

If I started over I would narrow the scope more. The project grew past what I could comfortably finish, and the lag in real-time hand tracking was the thing that bothered me most when using it: it felt really slow. Next time I would look for a faster way to do real-time tracking early on, instead of accepting the speed of the first working version.

My advice for someone starting a similar project: pick one feature and build it out one at a time, finishing and testing each before starting the next.

**Where it could go next:** the two-handed recordings, better detection of signs it does not know, more signs, faster real-time tracking, and a Learn mode.

## Credits and sources

- **PopSign v1.0**: ASL video dataset, CC BY 4.0. Used for training and testing; no clips are in the repository.
- **ASL-LEX 2.0**: sign facts, CC BY 4.0.
- **MediaPipe** (Google): hand tracking, Apache 2.0.
- **ONNX Runtime Web**: running the model in the browser.
- **PyTorch**: training. **Vite** and **TypeScript**: the app. **reveal.js**: the showcase slides.
- **Claude Code** (Anthropic): AI coding Agent used throughout; transcripts are saved in `transcripts/`.
- **ASL Citizen**: reviewed and not used (license).
- Research sources are listed in `research.md`.

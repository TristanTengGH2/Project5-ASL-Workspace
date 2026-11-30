# Research

> EDITING DIRECTIVE: DEVELOPER AND AGENT EDIT THIS FILE COLLABORATIVELY. THE DEVELOPER MUST REVIEW AND APPROVE ITS CONTENT.

Purpose: Keep the evidence, decisions, and current scope that guide the build.

## Working agreement

Developer: Direct the inquiry toward what the next decision needs, judge sources and options, make the consequential decisions, and keep this file current.

Agent: Read the project documents and inspect the project. Help investigate, compare options, and test assumptions quickly. Verify sources directly.

When you begin this step, start a fresh chat so its transcript stays clean. For example:

`Read the project documents and help me research what I need for the next build decision.`

## Inquiry and decisions

Record what informs your build decisions: the questions you investigated, useful sources and what they support, experiments and their results, and the decisions you made with your reasons. Distinguish evidence from assumptions; an Agent's recommendation alone is not evidence.

### Nov 2 — PopSign catalog source check

- The official download guide supports per-sign tar archives organized by dataset, category, split, and sign. It says website preview assets are altered for preview and should not be reused.
- `https://signdata.cc.gatech.edu/data/popsign_v1_0/game/train/after.tar` returned HTTP 200. The equivalent `popsign_v2_1` route returned HTTP 404, even though the website exposes a v2.1 page. The first catalog is therefore pinned to the verified `popsign_v1_0` download ID.
- Train, validation, and test archive URLs returned HTTP 200 for the five structural samples: `after`, `hear`, `pen`, `man`, and `puppy`.
- These five entries test the catalog structure only. They are not yet the approved model vocabulary and have not been assessed for visual distinction, variation, or suitability.
- Decision: build an open-source Handshape metadata catalog that references PopSign with stable IDs and provenance. Do not copy dataset media or represent the catalog as an authoritative ASL dictionary.

### Nov 5–6 — PopSign preprocessing feasibility

- The official PopSign v1.0 data card reports 250 one-handed smartphone signs, 47 signers, and 1.1 TB of identifiable video. The paper reports official signer-separated splits of 31 train, eight validation, and eight test signers. It also documents a hand-landmark LSTM baseline, left-dominant normalization, and a 60-frame input. Sources: [official data card](https://signdata.cc.gatech.edu/view/datasets/popsign_v1_0/index.html) and [NeurIPS 2023 paper](https://proceedings.neurips.cc/paper_files/paper/2023/file/00dada608b8db212ea7d9d92b24c68de-Paper-Datasets_and_Benchmarks.pdf).
- The `after` archives were measured at approximately 2.10 GB train, 0.76 GB validation, and 0.56 GB test. Downloading whole archives for an early feasibility run was rejected as wasteful. The uncompressed tar server supports byte ranges, so the project downloader indexes headers and retrieves selected MP4 members into Git-ignored storage.
- Three train clips from distinct filename signer prefixes produced `64 x 188` contract-v1 tensors. Hand detection covered 100%, 41%, and 62% of decoded frames; compact body anchors were available in 100% of frames. Local, ignored overlay images showed hand and body joints aligned with representative source frames. Missing hand detections during blur must remain explicit model input rather than being silently interpolated or filtered away.
- A bounded five-sign download stopped after two external failures: first a source-server read timeout and then DNS resolution failure. Nineteen clips were retained: `after` had 5 train/3 validation/3 test examples, and `hear` had 5 train/3 validation examples.
- A preliminary two-class held-out validation smoke test used five train clips and three validation clips per class. One-nearest-neighbor and class-centroid baselines each reached 4/6 top-1 (`66.7%`) but produced different confusion patterns. Synthetic idle and degraded inputs were always assigned a known class because no rejection threshold exists. This is not an integration-ready model and does not satisfy the five-sign recognition gate.
- Decision: keep landmark contract v1 and the range-based sample tooling. Do not export the two-class model. Resume the five-sign, signer-separated evaluation only after the official archive server is reachable; then revise or reduce the provisional 25-sign list in `training/vocabulary-candidates.md` using counts, overlay inspection, and confusion evidence.

### Nov 6 — Completed five-sign feasibility run

- The source server recovered and the bounded sample completed: 55 videos and 301.5 MB, with five training, three validation, and three test clips per sign across `after`, `hear`, `man`, `pen`, and `puppy`. Filename signer prefixes are distinct within each sign/split sample; the official archives keep train, validation, and test signers separated.
- All 55 clips produced `64 x 188` tensors. Selected body anchors were available in every decoded frame. Hand coverage varied from 12.2% to 100%. One `pen` training clip was a 755-frame outlier with 14% hand coverage; it remained in the honest first run rather than being removed after seeing results.
- Without dominant-hand normalization, validation top-1 was 40.0% for one-nearest-neighbor and 26.7% for class-centroid. The contract was corrected to canonical dominant/non-dominant slots because anatomical left/right slots unfairly encode signer handedness. With that correction, validation top-1 was 20.0% and 33.3%; test top-1 was 33.3% and 20.0%. The correction is retained as a fairness/input-contract rule even though it did not rescue the distance baselines.
- Re-testing the three low-coverage `after` validation clips with the PopSign paper's 0.5 detection/0.1 tracking setting changed coverage from 17.0/12.2/20.8% to 14.9/8.2/22.6%. This setting was rejected and the earlier 0.4 thresholds retained.
- Validation-only vocabulary reduction selected `hear` plus `puppy` for one-nearest-neighbor; it scored 5/6 on validation and 5/6 on test. This post-reduction two-class result is useful diagnostic evidence, not enough classes or examples for product integration. No model is exported.
- Decision required: either approve a larger per-class sample and one small temporal model, or reduce the first supported vocabulary to a deliberately tiny proof. Phase 3 browser integration remains blocked until the Developer sets the acceptable feasibility target.

### Nov 9 — Larger temporal-model checkpoint blocked by source TLS

- The Developer approved expanding to 20 training and five validation/test clips per sign, then evaluating one compact temporal model against a 70% held-out top-1 target.
- The official PopSign archive host rejected verified TLS connections. Its certificate is issued to `signdata.cc.gatech.edu` by the InCommon intermediate CA, has SHA-256 fingerprint `43:F9:B6:62:06:F6:49:40:20:BA:F7:BD:4A:EE:26:78:E4:16:AA:9D:82:46:C3:37:A4:12:C7:DA:6B:2F:F0:DE`, and expired Nov 8, 2026 at 19:54:03 UTC. The certificate contains no alternate hostname. Certificate verification was not disabled.
- A discovered [Hugging Face derivative](https://huggingface.co/datasets/sign/popsign-images) was rejected for this checkpoint: it is a third-party 90.8 GB image-frame release sampled at 5 FPS, so it would change provenance, input timing, and the shared browser/offline preprocessing contract. The separate [Kaggle landmark competition release](https://www.kaggle.com/competitions/asl-signs/data) is about 40 GB and also uses a different extraction contract.
- PyTorch 2.8.0 and a deterministic one-layer bidirectional GRU training pipeline were added locally. It uses validation-only early stopping, evaluates test once after restoring the best validation checkpoint, records confusion and synthetic negative behavior, and permits browser export only if both accuracy and unknown-rejection gates pass.
- A tooling smoke test on the existing 25 training clips ran for 50 epochs, restored epoch 15, reached 20.0% validation top-1 and 6.7% test top-1, and did not export. This is not the approved larger experiment and confirms that the small sample is insufficient; it must not be presented as the temporal-model decision result.
- Decision: wait for verified TLS on the official archive host, then resume the documented 150-clip download, extraction, and single-GRU run. Do not bypass certificate verification, substitute derivative data silently, add a second architecture, or begin Phase 3.

### Nov 9 — Cross-source feature audit

- The approved Google-landmark bridge produced 150 balanced examples across five signs and signer-disjoint `100 train / 25 validation / 25 test` splits. The one approved GRU scored 60.0% validation and 48.0% test top-1, below the 70% gate.
- The frozen Google-trained model initially scored 18.2% across the 55 existing PopSign clips and predicted `pen` for 41/55 examples. No PopSign example was used to refit the model or choose a threshold.
- Contract-v1 distribution comparison exposed an inverted canonical wrist side. Google dominant wrists averaged `x = -0.529` relative to the shoulder midpoint, while PopSign extracted with `--handedness-mode swap` averaged `x = +0.568`. Re-extracting the same clips with `keep` changed PopSign to `x = -0.568`, matching Google and the intended canonical-right image side.
- The frozen model's PopSign accuracy improved from 18.2% to 25.5% with corrected handedness, confirming that the old source correction was wrong. Accuracy remained inadequate and 45/55 examples were still predicted as `pen`, so handedness is not the only mismatch.
- Google sequences contain a median 26.5 source frames versus 64 for PopSign, a 2.42x frame-count difference before both are stretched or compressed to 64 model frames. PopSign includes a 755-frame outlier. This supports the existing requirement to isolate a reviewed signing interval; the current extractor instead resamples each entire clip.
- Optional body channels leak source/tracker identity. The Google adapter treats finite hip coordinates as present in every frame because the release has no visibility values; PopSign's tracker reports the two hips in under 1% of frames at the current visibility threshold. Facial/body `z` positions and continuous visibility values also shift across MediaPipe versions.
- A de-identified landmark-only sheet confirms the handedness reflection and shows substantial interval/motion differences without copying source-video pixels. It is stored locally under the ignored source-audit artifacts and indexed in `evidence/image-history.md`.
- **Recommendation pending Developer approval:** replace contract v1 with one source-neutral contract v2 before retraining. Apply explicit per-source handedness, trim a shared hand-presence/motion interval before resampling, remove optional hips, and retain only body/location coordinates and binary masks that both sources can supply comparably. Evaluate whether body/wrist `z` should be removed because the source tracker versions do not agree. Do not mix sources under contract v1 or add a second model architecture.

### Nov 9 — Contract-v2 and temporal-density decision

- The Developer approved a provisional source-neutral contract v2 and two explicit device modes. Standard mode prioritizes detailed hands and obtains upper-body anchors outside the critical hand path. Reduced mode keeps all 21 landmarks per hand but updates calibrated body anchors only occasionally; it cannot claim support for signs whose required inputs are unavailable.
- V2 contains 167 features per frame: two 67-feature hand slots and eleven upper-body anchors with x/y/presence. It keeps local hand x/y/z and relative wrist-depth movement, removes optional hips and body z, and keeps continuous tracker confidence only as quality metadata.
- A shared implementation passed a synthetic test for feature shape, dominant-hand canonicalization, active-interval selection, centered wrist depth, and 16/24/32/48 candidate tensors. The Google and PopSign adapters then emitted 150 and 55 v2 sequences respectively without conversion failures.
- A provisional fidelity test compared uniform nearest-frame candidates against all existing 64-frame evidence: 150 Google sequences and 55 corrected-handedness PopSign sequences. Thresholds required at least 85% median and 65% p10 motion retention per source plus no more than 5% p90 hand-presence coverage error.
- Sixteen, 24, and 32 frames failed. On PopSign, 32 retained 79.1% median wrist-path motion and 70.8% local hand motion. Forty-eight was the only passing count on both sources: Google retained 100% median wrist/hand motion with 83.8%/79.7% p10; PopSign retained 89.6%/88.4% median and 77.0%/73.6% p10. Presence coverage p90 error was 2.1% Google and 1.6% PopSign.
- The Developer provisionally approved 48. The post-trim check again found it was the only passing count. Google retained 100% median wrist and local-hand motion at 48 with p10 values above the 65% floor. PopSign retained 100% median motion, with 83.4% wrist and 78.7% hand p10 retention; its p90 presence-coverage error was 3.4%.
- Automatic trimming reduced the median Google sequence from 26.5 to 15 frames and the median PopSign sequence from 64 to 39. The 755-frame PopSign outlier was reduced to 110 frames. These figures show that the rule removes substantial inactive footage but do not prove every boundary is a sign rather than a tracked reach.
- The first three-frame review incorrectly treated one representative `after` clip as an invalid source example. A subsequent full 69-frame MediaPipe overlay showed a valid sign later in the clip: false hand-on-face landmarks occur intermittently in frames 0–18, frames 19–26 have no hand, and the real hand is tracked in frames 27–46. The longest-run selector tied the false and real runs and chose the earlier one, so the extracted interval—not the source clip—is invalid.
- The real hand rises from rest in frames 27–34 before the main movement. Linguistic segmentation distinguishes preparation from the meaningful stroke, but the model still needs a short lead-in to retain starting handshape, orientation, and location. The revised selector should prefer detection density and continuity, retain bounded context, and avoid relying on the handedness category score as a hand-validity score.
- **Recommendation pending Developer approval:** revise interval selection, regenerate both source adapters, and repeat the 48-frame fidelity test before training. The tracker remains the measured device bottleneck, so reducing to 32 would discard hand motion without halving live tracking cost.

### Nov 9 — Catalog extensions and transcription scope

- Established ASL vocabulary can expand through compounds, lexicalized fingerspelling, borrowing, and other language-specific processes. These processes do not justify automatically assembling arbitrary handshape, movement, and location pieces into a claimed new sign.
- Slang and informal variants are documented through community use and can differ by region, generation, community, register, and time. A future catalog entry would need meaning in context, source/attestation, region or community when known, register and sensitivity, related variants, review date, and verification status. Unsourced submissions must not be presented as accepted ASL.
- A five-week catalog could support sourced expression strategies for unfamiliar terms—an established sign, fingerspelling, an established compound, or an attributed descriptive strategy—and a term-request workflow. Automatic sign invention remains outside the approved product.
- Continuous recognition produces an unsegmented sign/gloss sequence; ASL-to-English translation additionally requires grammar, spatial reference, nonmanual information, context, and English generation. The current PopSign and Google sources contain isolated signs and do not support that claim. Natural fingerspelling and emerging slang add an open-vocabulary problem.
- **Developer decision:** continuous ASL-to-English transcription, including slang-aware transcription, is outside the five-week scope. If the isolated-sign product finishes early, it may be considered only as a separately specified research extension. A future isolated-result history must be labeled as an attempt history or recognition log, not a transcript.

## Scope

### Stretch goals

Keep the current stretch goals in priority order, starting from your approved pitch, noting cuts and additions.

1. Learn mode after the isolated recognition and lookup loop is stable.
2. Saved attempts and uploaded-video recognition after privacy and storage behavior are specified.
3. Sourced slang, regional-variant, and unfamiliar-term expression metadata after the core catalog is verified.
4. Continuous recognition or ASL-to-English transcription only if the five-week deliverables finish early and a continuous-language data, performance, and community-review plan is separately approved.

### Scope changes

Record consequential changes to the approved scope: what changed, why, and what was added or cut. Update `spec.md` when a change alters the intended behavior.

- **Nov 9:** Continuous ASL-to-English transcription was explicitly deferred beyond the five-week scope. The current project remains an isolated-sign recognizer and lookup tool. This prevents an isolated gloss log from being misrepresented as conversational translation and avoids silently expanding into continuous segmentation, grammar, face/nonmanual interpretation, open-vocabulary fingerspelling, and slang.
- **Nov 9:** The Developer decided to add letter-by-letter ASL fingerspelling recognition as a feature, motivated by words and variants (for example the two forms of `puppy`) that the isolated-sign vocabulary cannot cover. Scope is single letters held one at a time; fingerspelled words and phrases (sequence recognition and letter segmentation) stay out of scope. It does not change the isolated-sign unknown-detection problem. No training data is committed yet: no verified dataset found so far has isolated letters with signer IDs (see the datasets table). `spec.md` and `plan.md` are not yet revised for this change.

## Sources and credits

List every external source, code library, asset, and dataset you use, with its link, license or usage terms, and required credit.

### Datasets

| Source | Link | License or terms | Required credit | Status |
|---|---|---|---|---|
| PopSign ASL v1.0 (Georgia Tech, Deaf Professional Arts Network) | https://signdata.cc.gatech.edu/view/datasets/popsign_v1_0/ | CC BY 4.0 per its dataset page and supplemental licensing plan; suitable use: isolated sign recognition; unsuitable: continuous recognition and sign-to-English translation | Attribution to the dataset and its paper (NeurIPS 2023 Datasets and Benchmarks; DOI 10.52202/075280-0011) | Primary catalog/training candidate; v1.0 per-sign routes verified Nov 2; raw dataset is about 1.1 TB, so use sign-level subsets |
| ASL Citizen (Microsoft Research and collaborators) | https://www.microsoft.com/en-us/research/project/asl-citizen/ | [Dataset license](https://www.microsoft.com/en-us/research/project/asl-citizen/dataset-license/): non-commercial research use only; no distribution of the data or modifications; grant-back to Microsoft; silent on trained models | Cite Desai et al. 2023, "ASL Citizen: A Community-Sourced Dataset for Advancing Isolated Sign Language Recognition", arXiv:2304.05934 (BibTeX on the project page) | Not used yet. Permission email to ASL_Citizen@microsoft.com bounced (550 5.4.1) on Nov 2; question about trained models unresolved |
| ASL-LEX 2.0 | https://osf.io/zpha4/ | CC BY 4.0 per OSF project metadata; license of the example videos not checked | Cite Sehyr, Caselli, Cohen-Goldberg & Emmorey (2021), J. Deaf Studies and Deaf Education 26(2), 263-277, doi 10.1093/deafed/enaa038 | In use (Nov 16): `catalog/sign-facts.json` takes hand count, starting location, movement, and handshape for each supported sign, built by `training/build_sign_facts.py`; fields are dropped when ASL-LEX forms disagree. Its example videos are not used |
| Kaggle Google ISLR (asl-signs) | https://www.kaggle.com/competitions/asl-signs | CC BY 4.0 plus accepted Kaggle competition rules; landmark data must not be used for identification | Cite Chow et al., "Google - Isolated Sign Language Recognition," Kaggle 2023 | In use as a Phase 2 landmark-pipeline benchmark; 150 selected sequences remain local and are not redistributed |
| WLASL | https://github.com/dxli94/WLASL | C-UDA 1.0 | n/a | Not used: labels from video titles, documented gloss inconsistency (Neidle and Ballard, Boston University) |
| FSboard (Google) | https://www.kaggle.com/datasets/googleai/fsboard | CC BY 4.0 per the Kaggle dataset metadata (read via the Kaggle API on Nov 9); about 1.45 TB | Cite Georg et al., "FSboard: Over 3 million characters of ASL fingerspelling collected via smartphones" (CVPR 2025, arXiv:2407.15806) | Not used. 147 consenting Deaf signers, phone video of fingerspelled phrases, not isolated letters |
| SignAlphaSet (Mendeley Data) | https://data.mendeley.com/datasets/8fmvr9m98w/3 | CC BY 4.0 per its page | Cite the dataset (DOI 10.17632/8fmvr9m98w.3) | Inspected Nov 9 (archive SHA-256 verified): exactly 1,000 JPGs (296x296) for each of 26 letters including J and Z, shown as static poses; close-up hands on a dark cloth; consecutive files are near-duplicate frames; at least one repeated wristband across letters suggests few signers; no signer IDs. Not yet used for training |
| American Sign Language Alphabet Dataset (Mendeley Data) | https://data.mendeley.com/datasets/jdyksv2jhh/1 | CC BY 4.0 per its page; requires citing the dataset and its paper | Cite dataset (DOI 10.17632/jdyksv2jhh.1) and Cabana (2025) | Inspected Nov 9 (archive SHA-256 verified): 24 letters, no J or Z; about 88,000 Train JPGs (192-200 px) named by source video (1 to 5 videos per letter, so thousands of frames per video) and 720 Test JPGs (30 per letter) with a different naming style and varied real-world backgrounds; signers not stated. Not yet used for training |

**ASL Citizen license review (Nov 30, 2026).** The Microsoft Research License Terms allow use and modification "solely for non-commercial, non-revenue generating, research purposes", consistent with participant consent; they prohibit distributing the data or modifications to it, hosting the materials as a stand-alone solution, and require destroying personal data when the research ends. No attribution is required. The terms are silent on trained models and extracted landmarks. Working rule until answered: use it only for local training, keep videos, landmarks and weights git-ignored, and do not publish a model trained on it. The Developer emailed ASL_Citizen@microsoft.com on 2026-11-30 (3:50 PM) asking whether student projects, extracted landmarks, trained weights and a public non-commercial browser app are covered. The message bounced (550 5.4.1 "Recipient address rejected: Access denied"), so Microsoft never received it, even though that is the only address the project page lists (for commercial-use inquiries). Status: unanswered; need another contact route. No ASL Citizen data has been downloaded. No studio director license requirement exists yet.

### Code libraries and models

| Source | Link | License | Credit | Status |
|---|---|---|---|---|
| MediaPipe Tasks Vision (Hand Landmarker) | https://github.com/google/mediapipe | Apache 2.0 (repository license); the downloaded hand_landmarker.task model file's own terms still to confirm | Google MediaPipe | In use in the tracking spike |
| Ajv JSON Schema validator | https://github.com/ajv-validator/ajv | MIT | Ajv | Used at development time to validate the sign catalog |
| Vite, TypeScript | https://vite.dev, https://www.typescriptlang.org | MIT, Apache 2.0 (verify at install time) | n/a | In use |

### Background sources

- Learner lookup research: Towards an AI-Driven Video-Based American Sign Language Dictionary, https://arxiv.org/html/2504.05857v1
- Camera-based lookup prototypes: https://link.springer.com/chapter/10.1007/978-3-030-70650-0_14 and https://arxiv.org/abs/2407.13571v1
- Deaf community perspectives on sign language technology: Northeastern survey (2026), https://news.northeastern.edu/2026/03/19/sign-language-technology-skepticism/
- ASL variation documentation approach: ASL Signbank FAQ, https://aslsignbank.haskins.yale.edu/about/FAQs/
- ASL lexical and phonological metadata: ASL-LEX 2.0, https://asl-lex.org/about.html
- Sign preparation, stroke, retraction, and movement-epenthesis segmentation: Yang, Sarkar & Loeding (2010), https://pubmed.ncbi.nlm.nih.gov/20075472/
- MediaPipe Hand Landmarker outputs and confidence thresholds: https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker?tab=Python
- Continuous ASL dataset and coarticulation evidence: How2Sign, https://openaccess.thecvf.com/content/CVPR2021/html/Duarte_How2Sign_A_Large-Scale_Multimodal_Dataset_for_Continuous_American_Sign_Language_CVPR_2021_paper.html
- Fingerspelling within ASL-to-English translation: Tanzer (2025), https://aclanthology.org/2025.naacl-long.19/

### Assets

- **Logo draft** (`reference/handshape-logo-draft.png`): AI-generated image. Generated by the Developer with ChatGPT (OpenAI) from a prompt written with the Agent; exact model and date: [Developer to fill in]. Usage terms: [Developer to check the tool's terms for generated images]. Not a human-drawn asset; the hand shape is abstract and does not depict a specific ASL sign.

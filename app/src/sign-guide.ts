// "How to sign" reference. Shows one representative PopSign hand-landmark animation per
// supported sign (no video, no face) plus verified facts from ASL-LEX. See spec.md
// ("How to sign" reference) for scope and attribution.

import { canMirrorOtherHand, loadSignFacts, lookAlikesOf, matchesFilter, NO_FILTER, type FactsFile, type SignFacts, type SignFilter } from "./facts";
import { drawBodyScene, drawHandScene, FINGERS, sceneExtent, withMirroredOtherHand, type ReferenceMotion } from "./reference-draw";

interface SignReference extends ReferenceMotion { gloss: string; provenance?: "popsign" | "recorded" }
interface ReferenceFile { frames: number; attribution: string; recordedAttribution?: string; signs: Record<string, SignReference> }
const FRAMES_PER_SECOND = 16;

// Plain-language labels for the ASL-LEX codes the app shows.
const LOCATION_WORDS: Record<string, string> = {
  Head: "head", Body: "body", Neutral: "in front of the body", Hand: "the other hand", Arm: "arm",
  Eye: "near the eye", Forehead: "forehead", CheekNose: "cheek or nose", Chin: "chin", Mouth: "mouth",
  HeadAway: "beside the head", TorsoTop: "upper chest", Other: "elsewhere",
};
const MOVEMENT_WORDS: Record<string, string> = {
  Straight: "straight", Curved: "curved", Circular: "circular", None: "no path movement", Other: "other",
};

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const titleCase = (text: string) => `${text[0].toUpperCase()}${text.slice(1)}`;
/** Codes without a plain-language label are shown as split words rather than guessed at. */
const codeWords = (code: string, words: Record<string, string>) => words[code] ?? code.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase();
const handshapeLabel = (code: string) => code.replaceAll("_", " ");

export class SignGuide {
  private dialog = $<HTMLDialogElement>("sign-guide");
  private list = $("guide-list");
  private title = $("guide-sign");
  private body = $<HTMLCanvasElement>("guide-canvas");
  private closeup = $<HTMLCanvasElement>("guide-closeup");
  private steps = ["guide-step-start", "guide-step-middle", "guide-step-end"].map((id) => $<HTMLCanvasElement>(id));
  private playButton = $<HTMLButtonElement>("guide-play");
  private scrubber = $<HTMLInputElement>("guide-frame");
  private facts = $("guide-facts");
  private caption = $("guide-caption");
  private attribution = $("guide-attribution");
  private countNote = $("filter-count");
  private data: ReferenceFile | null = null;
  private factData: FactsFile | null = null;
  private selected = "";
  private filter: SignFilter = { ...NO_FILTER };
  /** What is drawn for the selected sign: the reference, plus a mirrored other hand when the rule allows. */
  private motion: ReferenceMotion | null = null;
  private mirroredOther = false;
  private frame = 0;
  private playing = false;
  private lastTick = 0;
  private animationId = 0;
  private reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

  constructor(private mirrored: () => boolean) {
    $("guide-close").addEventListener("click", () => this.dialog.close());
    this.dialog.addEventListener("close", () => this.pause());
    this.playButton.addEventListener("click", () => (this.playing ? this.pause() : this.play()));
    this.scrubber.addEventListener("input", () => {
      this.pause();
      this.frame = Number(this.scrubber.value);
      this.draw();
    });
    $("guide-legend").replaceChildren(...FINGERS.map((finger) => {
      const item = document.createElement("span");
      item.textContent = finger.name;
      item.style.color = finger.color;
      return item;
    }));
  }

  async open(signId?: string): Promise<void> {
    if (!this.data) {
      try {
        const base = import.meta.env.BASE_URL;
        const [references, facts] = await Promise.all([
          fetch(`${base}data/sign-references.json`).then((response) => response.json() as Promise<ReferenceFile>),
          loadSignFacts(),
        ]);
        this.data = references;
        this.factData = facts;
      } catch (error) {
        this.caption.textContent = `The sign references could not be loaded (${(error as Error).message}).`;
        this.dialog.showModal();
        return;
      }
      this.buildFilters();
      this.buildList();
    }
    // Opening a specific sign (from a result) must always show it, so drop filters that hide it.
    if (signId && !matchesFilter(this.factData!.signs[signId], this.filter)) this.clearFilters();
    this.dialog.showModal();
    this.select(signId && this.data.signs[signId] ? signId : this.selected || Object.keys(this.data.signs)[0]);
  }

  /** Fill the location and movement menus with only the values the supported signs actually have. */
  private buildFilters(): void {
    const facts = Object.values(this.factData!.signs);
    const fill = (id: string, values: Array<string | null>, words: Record<string, string>) => {
      const select = $<HTMLSelectElement>(id);
      select.replaceChildren(new Option("Any", ""), ...[...new Set(values.filter((value): value is string => Boolean(value)))].sort().map((value) => new Option(titleCase(codeWords(value, words)), value)));
    };
    fill("filter-location", facts.map((item) => item.majorLocation), LOCATION_WORDS);
    fill("filter-movement", facts.map((item) => item.movement), MOVEMENT_WORDS);
    const apply = () => {
      this.filter = { hands: $<HTMLSelectElement>("filter-hands").value as SignFilter["hands"], location: $<HTMLSelectElement>("filter-location").value, movement: $<HTMLSelectElement>("filter-movement").value };
      this.buildList();
    };
    ["filter-hands", "filter-location", "filter-movement"].forEach((id) => $(id).addEventListener("change", apply));
    $("filter-clear").addEventListener("click", () => this.clearFilters());
  }

  private clearFilters(): void {
    ["filter-hands", "filter-location", "filter-movement"].forEach((id) => { $<HTMLSelectElement>(id).value = ""; });
    this.filter = { ...NO_FILTER };
    this.buildList();
  }

  private buildList(): void {
    const all = Object.entries(this.data!.signs);
    const shown = all.filter(([id]) => matchesFilter(this.factData!.signs[id], this.filter));
    this.list.replaceChildren(...shown.map(([id, sign]) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = sign.gloss;
      button.dataset.signId = id;
      button.setAttribute("aria-current", String(id === this.selected));
      button.addEventListener("click", () => this.select(id));
      item.append(button);
      return item;
    }));
    this.countNote.textContent = shown.length === all.length ? `${all.length} signs` : shown.length ? `${shown.length} of ${all.length} signs match` : "No sign matches all three choices. Clear a filter to see more.";
  }

  private select(signId: string): void {
    this.selected = signId;
    const sign = this.data!.signs[signId];
    this.title.textContent = titleCase(sign.gloss);
    this.body.setAttribute("aria-label", `Animated hand position for the sign ${sign.gloss}`);
    this.closeup.setAttribute("aria-label", `Close-up of the hand shape for the sign ${sign.gloss}`);
    const facts = this.factData!.signs[signId];
    this.mirroredOther = !sign.otherFrames && canMirrorOtherHand(facts);
    this.motion = this.mirroredOther ? withMirroredOtherHand(sign) : sign;
    this.renderFacts(facts, Boolean(sign.otherFrames), lookAlikesOf(signId, this.factData!.signs).map((id) => this.data!.signs[id]?.gloss ?? id));
    const origin = sign.provenance === "recorded" ? this.data!.recordedAttribution ?? "Recorded for this app; only hand landmarks are kept." : this.data!.attribution;
    this.attribution.textContent = `${origin} Sign details: ${this.factData!.source.name} (${this.factData!.source.citation}), ${this.factData!.source.license}. ${this.factData!.source.note}`;
    this.list.querySelectorAll("button").forEach((button) => {
      button.setAttribute("aria-current", String(button.dataset.signId === signId));
    });
    this.scrubber.max = String(this.data!.frames - 1);
    this.frame = this.reducedMotion.matches ? Math.floor(this.data!.frames / 2) : 0;
    this.scrubber.value = String(this.frame);
    if (this.reducedMotion.matches) { this.pause(); this.draw(); } else this.play();
  }

  /** Verified facts first; the animation caption states what the animation does not show. */
  private renderFacts(facts: SignFacts | undefined, showsOtherHand: boolean, lookAlikes: string[]): void {
    const rows: Array<[string, string]> = [];
    if (facts) {
      const hands = { one: "One hand", two: "Two hands", varies: "Forms differ: some use one hand, some two", unknown: "Not in ASL-LEX, so not verified" }[facts.hands];
      rows.push(["Hands", hands]);
      if (facts.majorLocation) {
        const place = codeWords(facts.majorLocation, LOCATION_WORDS);
        const detail = facts.minorLocation && facts.minorLocation !== facts.majorLocation ? codeWords(facts.minorLocation, LOCATION_WORDS) : "";
        rows.push(["Starts at", detail && detail !== place ? `${place} (${detail})` : place]);
      }
      if (facts.movement) {
        const repeats = facts.repeated === "1" ? ", repeated" : facts.repeated === "0" ? ", not repeated" : "";
        rows.push(["Movement", `${codeWords(facts.movement, MOVEMENT_WORDS)}${repeats}`]);
      }
      if (facts.handshape) {
        const other = facts.hands === "two" && facts.nonDominantHandshape && facts.nonDominantHandshape !== "NA" ? `; other hand: ${handshapeLabel(facts.nonDominantHandshape)}` : "";
        rows.push(["Handshape", `${handshapeLabel(facts.handshape)}${other}`]);
      }
    }
    if (lookAlikes.length) rows.push(["Looks like", `${lookAlikes.join(", ")} (same ASL-LEX coding; this app cannot reliably tell them apart)`]);
    this.facts.replaceChildren(...rows.flatMap(([term, value]) => {
      const dt = document.createElement("dt");
      dt.textContent = term;
      const dd = document.createElement("dd");
      dd.textContent = titleCase(value);
      return [dt, dd];
    }));
    const own = "This animation shows the signing hand as tracked in one PopSign example.";
    const hands = facts?.hands ?? "unknown";
    this.caption.textContent = showsOtherHand
      ? "The solid hand is the signing hand. The faded hand is the other hand."
      : this.mirroredOther ? "The solid hand is the signing hand, from one PopSign example. The faded hand is only a mirror copy: ASL-LEX codes this sign as symmetrical with the same handshape on both hands, so the other hand is drawn as a reflection. It is approximate, and the real other hand may move at a slightly different time."
      : hands === "one" ? own
      : hands === "two" ? "This sign uses two hands. The example was recorded with one hand, so only the signing hand is drawn and the other hand is not shown. Sign it with both hands; the app reads your signing hand."
      : hands === "varies" ? `Some forms of this sign use two hands. ${own} The other hand is not drawn.`
      : `${own} ASL-LEX has no entry for this sign, so the number of hands is not verified.`;
  }

  private play(): void {
    this.playing = true;
    this.playButton.textContent = "Pause";
    this.lastTick = performance.now();
    cancelAnimationFrame(this.animationId);
    const step = (now: number) => {
      if (!this.playing) return;
      if (now - this.lastTick >= 1000 / FRAMES_PER_SECOND) {
        this.lastTick = now;
        this.frame = (this.frame + 1) % this.data!.frames;
        this.scrubber.value = String(this.frame);
        this.draw();
      }
      this.animationId = requestAnimationFrame(step);
    };
    this.animationId = requestAnimationFrame(step);
  }

  private pause(): void {
    this.playing = false;
    cancelAnimationFrame(this.animationId);
    this.playButton.textContent = "Play";
    if (this.data && this.selected) this.draw();
  }

  private draw(): void {
    const motion = this.motion!;
    drawBodyScene(this.body, motion, this.frame, this.mirrored());
    const extent = sceneExtent(motion);
    drawHandScene(this.closeup, motion, this.frame, this.mirrored(), extent);
    const last = motion.frames.length - 1;
    [0, Math.floor(last / 2), last].forEach((index, position) => drawHandScene(this.steps[position], motion, index, this.mirrored(), extent));
  }
}

// Run with: npm test
import { readFileSync } from "node:fs";
import { canMirrorOtherHand, matchesFilter, NO_FILTER, lookAlike, lookAlikeMessage, lookAlikesOf, type FactsFile } from "../src/facts.ts";

const facts = JSON.parse(readFileSync(new URL("../../catalog/sign-facts.json", import.meta.url), "utf8")) as FactsFile;
const id = (gloss: string) => `popsign-v1-0:game:${gloss}`;
let failures = 0;
const check = (name: string, ok: boolean) => { console.log(`${ok ? "PASS" : "FAIL"} ${name}`); if (!ok) failures++; };

const pairs = Object.keys(facts.signs).flatMap((a) => lookAlikesOf(a, facts.signs).filter((b) => a < b).map((b) => `${a.split(":").pop()}/${b.split(":").pop()}`));
check(`the only look-alike pair among the supported signs is boat/book (found: ${pairs.join(", ") || "none"})`, pairs.length === 1 && pairs[0] === "boat/book");
check("a sign is not a look-alike of itself", !lookAlikesOf(id("book"), facts.signs).includes(id("book")));
const message = lookAlikeMessage([{ id: id("book"), label: "book" }, { id: id("apple"), label: "apple" }, { id: id("boat"), label: "boat" }], facts.signs);
check("book and boat in the top three produce a note", message !== null && message.startsWith("book and boat look alike"));
check("no note when look-alikes are not both shown", lookAlikeMessage([{ id: id("book"), label: "book" }, { id: id("apple"), label: "apple" }], facts.signs) === null);
const base = facts.signs[id("book")];
check("a field ASL-LEX leaves out never counts as a match", !lookAlike({ ...base, movement: null }, { ...base, movement: null }));
check("signs whose forms vary in hand count are never look-alikes", !lookAlike({ ...base, hands: "varies" }, { ...base, hands: "varies" }));
const mirrored = Object.keys(facts.signs).filter((key) => canMirrorOtherHand(facts.signs[key])).map((key) => key.split(":").pop()).sort();
check(`only symmetrical two-handed signs with one shared known handshape get a mirrored hand (found: ${mirrored.join(", ")})`, mirrored.join(",") === "animal,bedroom,boat,book");
check("awake (different handshapes), all (asymmetrical) and cloud (no handshape) are not mirrored", ["awake", "all", "cloud"].every((gloss) => !canMirrorOtherHand(facts.signs[id(gloss)])));
check("one-handed and missing facts never get a mirrored hand", !canMirrorOtherHand(facts.signs[id("apple")]) && !canMirrorOtherHand(undefined));
const matching = (filter: Partial<typeof NO_FILTER>) => Object.keys(facts.signs).filter((key) => matchesFilter(facts.signs[key], { ...NO_FILTER, ...filter })).map((key) => key.split(":").pop());
check("no filter keeps all 20 signs", matching({}).length === Object.keys(facts.signs).length);
check("hands filter 'two' returns the ten two-handed signs plus the one whose hand count varies", matching({ hands: "two" }).length === 11 && matching({ hands: "two" }).includes("cat") && !matching({ hands: "two" }).includes("apple"));
check("a sign with no ASL-LEX entry (another) never matches a hands filter", !matching({ hands: "one" }).includes("another") && !matching({ hands: "two" }).includes("another"));
check("filters combine (two hands + head location is a subset of each)", matching({ hands: "two", location: "Head" }).every((gloss) => matching({ hands: "two" }).includes(gloss) && matching({ location: "Head" }).includes(gloss)));
check("a field ASL-LEX leaves out never matches an active location filter", !matchesFilter({ ...base, majorLocation: null }, { ...NO_FILTER, location: "Head" }));
process.exit(failures ? 1 : 0);

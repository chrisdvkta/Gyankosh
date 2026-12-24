import assert from "node:assert/strict";
import test from "node:test";
import en from "../locales/en.json" with { type: "json" };
import ne from "../locales/ne.json" with { type: "json" };
import neServer from "../locales/server.ne.json" with { type: "json" };
import { translateServerText } from "./server-text.ts";
import { createSseParser } from "./sse.ts";
import { highlight, initial, parseBlocks, parseInline, parseWhole, safeUrl } from "./text.ts";

test("both languages have the same keys and placeholders", () => {
  const holes = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort().join();
  assert.deepEqual(Object.keys(ne).sort(), Object.keys(en).sort());
  for (const key of Object.keys(en) as (keyof typeof en)[]) {
    assert.ok(ne[key].trim(), key);
    assert.equal(holes(ne[key]), holes(en[key]), key);
  }
  for (const messages of [en, ne]) assert.equal(messages["date.months"].split(",").length, 12);
});

test("server-sent events survive any chunk boundary", () => {
  const stream = ': wait\r\n\r\nevent: token\r\ndata: {"text":"पानी"}\r\n\r\nevent: done\ndata: {}\n\n';
  const expected = [{ event: "token", data: '{"text":"पानी"}' }, { event: "done", data: "{}" }];
  for (let size = 1; size <= stream.length; size++) {
    const parse = createSseParser();
    const events = [];
    for (let at = 0; at < stream.length; at += size) events.push(...parse(stream.slice(at, at + size)));
    assert.deepEqual(events, expected, `chunks of ${size}`);
  }
});

test("citations are read in both scripts and inside bold text", () => {
  assert.deepEqual(parseInline("क [१, 2]"), [{ type: "text", text: "क " }, { type: "cite", numbers: [1, 2] }]);
  assert.deepEqual(parseInline("**a [3]**"), [{ type: "strong", children: [{ type: "text", text: "a " }, { type: "cite", numbers: [3] }] }]);
  assert.deepEqual(parseInline("2*3*4 [2024]"), [{ type: "text", text: "2*3*4 [2024]" }]);
});

test("lists, headings and unfinished code become blocks", () => {
  assert.deepEqual(parseBlocks("## शीर्षक\n१. एक\n२. दुई\n\n- a\n  more\n- b\n\nend"), [
    { type: "h", text: "शीर्षक" },
    { type: "ol", start: 1, devanagari: true, items: ["एक", "दुई"] },
    { type: "ul", items: ["a more", "b"] },
    { type: "p", text: "end" },
  ]);
  assert.deepEqual(parseBlocks("```\nx = 1"), [{ type: "code", text: "x = 1" }]);
  assert.deepEqual(parseBlocks(""), []);
});

test("highlighting marks whole words and keeps the text unchanged", () => {
  const hits = (text: string, query: string) => {
    const parts = highlight(text, query);
    assert.equal(parts.map((part) => part.text).join(""), text);
    return parts.filter((part) => part.hit).map((part) => part.text);
  };
  assert.deepEqual(hits("पानीको चक्र र विद्यार्थी", "पानी विद"), ["पानीको", "विद्यार्थी"]);
  assert.deepEqual(hits("This is the island", "is"), ["is", "island"].slice(0, 2));
  assert.deepEqual(hits("C++ (a+b)* costs $5", "(a+b)* $ c++"), []);
  assert.deepEqual(hits("nothing", "  "), []);
});

test("server sentences are translated with their changing parts", () => {
  const translate = (text: string) => translateServerText(text, neServer, (n) => `<${n}>`);
  assert.equal(translate("The PDF is too large."), "यो PDF धेरै ठूलो छ।");
  assert.equal(translate("3 of 40 pages have no text (pictures or blank) and were left out."), "<40> मध्ये <3> पृष्ठमा अक्षर छैन (तस्बिर वा खाली), त्यसैले छोडियो।");
  assert.equal(translate("Only the abstract was added. The PDF is too large."), "सार मात्र थपियो। यो PDF धेरै ठूलो छ।");
  assert.equal(translate("Something new."), null);
  for (const [source, target] of Object.entries(neServer)) for (const hole of target.match(/\{\w+\}/g) ?? []) assert.ok(source.includes(hole), source);
});

test("small helpers", () => {
  assert.equal(parseWhole(" १२ "), 12);
  assert.equal(parseWhole("1.5"), null);
  assert.equal(parseWhole("-3"), null);
  assert.equal(initial(" किरण"), "कि");
  assert.equal(initial("asha"), "A");
  assert.equal(initial(""), "?");
  assert.equal(safeUrl("javascript:alert(1)"), null);
  assert.equal(safeUrl("https://arxiv.org/abs/1"), "https://arxiv.org/abs/1");
});

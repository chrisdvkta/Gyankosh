// Just enough Markdown for what small local models write. It produces data, never HTML.
export type Inline =
  | { type: "text"; text: string }
  | { type: "code"; text: string }
  | { type: "strong" | "em"; children: Inline[] }
  | { type: "cite"; numbers: number[] };
export type Block =
  | { type: "p"; text: string }
  | { type: "h"; text: string }
  | { type: "code"; text: string }
  | { type: "ul"; items: string[] }
  | { type: "ol"; start: number; devanagari: boolean; items: string[] };

const DIGIT = "[0-9०-९]";
const INLINE = new RegExp(
  [
    "`([^`\\n]+)`",
    "\\*\\*(?=\\S)([^\\n]+?)\\*\\*",
    "(?<![\\p{L}\\p{N}*])\\*(?=[^\\s*])([^*\\n]*[^\\s*])\\*(?![\\p{L}\\p{N}*])",
    `\\[(${DIGIT}{1,3}(?:\\s*,\\s*${DIGIT}{1,3})*)\\]`,
  ].join("|"),
  "gu",
);

const toNumber = (digits: string) => Number(digits.replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x966)));

export function parseInline(text: string): Inline[] {
  const out: Inline[] = [];
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    if (match.index > last) out.push({ type: "text", text: text.slice(last, match.index) });
    const [, code, strong, em, cite] = match;
    if (code !== undefined) out.push({ type: "code", text: code });
    else if (strong !== undefined) out.push({ type: "strong", children: parseInline(strong) });
    else if (em !== undefined) out.push({ type: "em", children: parseInline(em) });
    else out.push({ type: "cite", numbers: cite.split(",").map((n) => toNumber(n.trim())) });
    last = match.index + match[0].length;
  }
  if (last < text.length) out.push({ type: "text", text: text.slice(last) });
  return out;
}

export function parseBlocks(source: string): Block[] {
  const blocks: Block[] = [];
  let code: string[] | null = null;
  let gap = true;
  for (const line of source.replace(/\r\n?/g, "\n").split("\n")) {
    if (/^\s*```/.test(line)) {
      if (code) {
        blocks.push({ type: "code", text: code.join("\n") });
        code = null;
      } else code = [];
      gap = true;
      continue;
    }
    if (code) {
      code.push(line);
      continue;
    }
    if (!line.trim()) {
      gap = true;
      continue;
    }
    const previous = blocks[blocks.length - 1];
    const heading = /^\s{0,3}#{1,6}\s+(.*?)\s*#*$/.exec(line);
    const bullet = /^\s*[-*•]\s+(.*)$/.exec(line);
    const numbered = new RegExp(`^\\s*(${DIGIT}{1,3})[.)]\\s+(.*)$`).exec(line);
    if (heading) blocks.push({ type: "h", text: heading[1] });
    else if (bullet) {
      if (previous?.type === "ul") previous.items.push(bullet[1]);
      else blocks.push({ type: "ul", items: [bullet[1]] });
    } else if (numbered) {
      const n = toNumber(numbered[1]);
      if (previous?.type === "ol" && n === previous.start + previous.items.length) previous.items.push(numbered[2]);
      else blocks.push({ type: "ol", start: n, devanagari: /[०-९]/.test(numbered[1]), items: [numbered[2]] });
    } else if (!gap && (previous?.type === "ul" || previous?.type === "ol")) {
      previous.items[previous.items.length - 1] += ` ${line.trim()}`;
    } else if (!gap && previous?.type === "p") previous.text += `\n${line.trim()}`;
    else blocks.push({ type: "p", text: line.trim() });
    gap = false;
  }
  if (code) blocks.push({ type: "code", text: code.join("\n") });
  return blocks;
}

/** First visible character. Devanagari letters keep their vowel signs. */
export function initial(name: string): string {
  const text = name.trim();
  if (!text) return "?";
  if (typeof Intl.Segmenter === "function") {
    for (const { segment } of new Intl.Segmenter(undefined, { granularity: "grapheme" }).segment(text)) return segment.toLocaleUpperCase();
  }
  return (/^\P{M}\p{M}*/u.exec(text)?.[0] ?? text[0]).toLocaleUpperCase();
}

/** Only web links from document metadata may be opened; never javascript: or file: ones. */
export function safeUrl(url: unknown): string | null {
  if (typeof url !== "string") return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : null;
  } catch {
    return null;
  }
}

/**
 * Splits text into plain and matching parts for a search. A match runs to the end of the word, because
 * Nepali adds endings to words and cutting a word in the middle would break its joined letters.
 */
export function highlight(text: string, query: string): { text: string; hit: boolean }[] {
  const words = [...new Set(query.normalize("NFC").match(/[\p{L}\p{M}\p{N}]{2,}/gu) ?? [])];
  if (!words.length) return [{ text, hit: false }];
  words.sort((a, b) => b.length - a.length);
  const pattern = new RegExp(`(?<![\\p{L}\\p{M}\\p{N}])(?:${words.join("|")})[\\p{L}\\p{M}\\p{N}\\u200c\\u200d]*`, "giu");
  const parts: { text: string; hit: boolean }[] = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    if (match.index > last) parts.push({ text: text.slice(last, match.index), hit: false });
    parts.push({ text: match[0], hit: true });
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), hit: false });
  return parts;
}

/** Digits typed in either script, or null when it is not a whole number. */
export function parseWhole(value: string): number | null {
  const digits = value.trim();
  return new RegExp(`^${DIGIT}{1,9}$`).test(digits) ? toNumber(digits) : null;
}

/**
 * The server writes its messages in English. This finds the matching sentence in a language's table, where
 * `{name}` stands for a changing part, and fills those parts into the translation. A part may itself be a
 * known sentence. Returns null for a sentence that is not in the table; show the English then.
 */
export function translateServerText(message: string, table: Record<string, string>, digits: (n: number) => string): string | null {
  if (Object.hasOwn(table, message)) return table[message];
  for (const [source, target] of Object.entries(table)) {
    if (!source.includes("{")) continue;
    const pattern = source.split(/\{(\w+)\}/).map((part, index) => (index % 2 ? `(?<${part}>.+)` : part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
    const found = new RegExp(`^${pattern.join("")}$`, "su").exec(message)?.groups;
    if (!found) continue;
    return target.replace(/\{(\w+)\}/g, (_, name: string) => {
      const value = found[name];
      return /^\d+$/.test(value) ? digits(Number(value)) : (translateServerText(value, table, digits) ?? value);
    });
  }
  return null;
}

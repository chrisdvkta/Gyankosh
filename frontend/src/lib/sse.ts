export interface SseEvent { event: string; data: string }

/** Incremental text/event-stream parser. Feed it raw text; it returns the events completed so far. */
export function createSseParser() {
  let buffer = "";
  let event = "";
  let data: string[] = [];

  return (text: string): SseEvent[] => {
    buffer += text;
    const events: SseEvent[] = [];
    for (;;) {
      const at = buffer.search(/[\r\n]/);
      if (at < 0) break;
      // A trailing CR may be the first half of CRLF: wait for the next chunk.
      if (buffer[at] === "\r" && at === buffer.length - 1) break;
      const line = buffer.slice(0, at);
      buffer = buffer.slice(at + (buffer.startsWith("\r\n", at) ? 2 : 1));

      if (line === "") {
        if (data.length) events.push({ event: event || "message", data: data.join("\n") });
        event = "";
        data = [];
        continue;
      }
      if (line.startsWith(":")) continue;
      const colon = line.indexOf(":");
      const field = colon < 0 ? line : line.slice(0, colon);
      const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
      if (field === "event") event = value;
      else if (field === "data") data.push(value);
    }
    return events;
  };
}

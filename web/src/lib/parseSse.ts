export interface SseEvent {
  event: string;
  data: string;
  id?: string;
}

export interface SseParser {
  /** Feed a decoded text chunk; returns events completed by it. */
  push(chunk: string): SseEvent[];
  /** Flush at end of stream; a final event without a blank line is still emitted. */
  end(): SseEvent[];
}

/**
 * Incremental Server-Sent Events parser. Handles events split across chunks,
 * CRLF / CR / LF line endings, multi-line data, comments and a leading BOM.
 */
export function createSseParser(): SseParser {
  let buffer = "";
  let started = false;
  let event = "";
  let dataLines: string[] = [];
  let id: string | undefined;
  let hasData = false;

  function dispatch(out: SseEvent[]): void {
    if (hasData) {
      const ev: SseEvent = { event: event || "message", data: dataLines.join("\n") };
      if (id !== undefined) ev.id = id;
      out.push(ev);
    }
    event = "";
    dataLines = [];
    hasData = false;
  }

  function processLine(line: string, out: SseEvent[]): void {
    if (line === "") return dispatch(out);
    if (line.startsWith(":")) return;
    const idx = line.indexOf(":");
    let field = line;
    let value = "";
    if (idx !== -1) {
      field = line.slice(0, idx);
      value = line.slice(idx + 1);
      if (value.startsWith(" ")) value = value.slice(1);
    }
    if (field === "event") event = value;
    else if (field === "data") {
      dataLines.push(value);
      hasData = true;
    } else if (field === "id") id = value;
  }

  function drain(final: boolean, out: SseEvent[]): void {
    let pos = 0;
    for (;;) {
      const m = /\r\n|\r|\n/.exec(buffer.slice(pos));
      if (!m) break;
      const end = pos + m.index;
      const termLen = m[0].length;
      // A trailing lone CR may be the first half of CRLF: wait for more input.
      if (!final && m[0] === "\r" && end + 1 === buffer.length) break;
      processLine(buffer.slice(pos, end), out);
      pos = end + termLen;
    }
    buffer = buffer.slice(pos);
  }

  return {
    push(chunk) {
      if (!started && chunk.length > 0) {
        started = true;
        if (chunk.charCodeAt(0) === 0xfeff) chunk = chunk.slice(1);
      }
      buffer += chunk;
      const out: SseEvent[] = [];
      drain(false, out);
      return out;
    },
    end() {
      const out: SseEvent[] = [];
      drain(true, out);
      if (buffer.length > 0) {
        processLine(buffer, out);
        buffer = "";
      }
      dispatch(out);
      return out;
    },
  };
}

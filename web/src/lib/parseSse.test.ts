import { describe, expect, it } from "vitest";
import { createSseParser, type SseEvent } from "./parseSse";

function parseAll(chunks: string[]): SseEvent[] {
  const p = createSseParser();
  const out: SseEvent[] = [];
  for (const c of chunks) out.push(...p.push(c));
  out.push(...p.end());
  return out;
}

describe("parseSse", () => {
  it("parses a single event", () => {
    expect(parseAll(['event: token\ndata: {"text":"hi"}\n\n'])).toEqual([{ event: "token", data: '{"text":"hi"}' }]);
  });

  it("defaults the event name to message", () => {
    expect(parseAll(["data: x\n\n"])).toEqual([{ event: "message", data: "x" }]);
  });

  it("parses several events in one chunk", () => {
    const out = parseAll(["event: a\ndata: 1\n\nevent: b\ndata: 2\n\n"]);
    expect(out.map((e) => e.event)).toEqual(["a", "b"]);
  });

  it("handles an event split mid-line across chunks", () => {
    expect(parseAll(["eve", "nt: tok", "en\nda", 'ta: {"a"', ":1}\n", "\n"])).toEqual([{ event: "token", data: '{"a":1}' }]);
  });

  it("handles a split between the two newlines of a terminator", () => {
    expect(parseAll(["event: a\ndata: 1\n", "\nevent: b\ndata: 2\n\n"]).map((e) => e.data)).toEqual(["1", "2"]);
  });

  it("emits nothing until the blank line arrives", () => {
    const p = createSseParser();
    expect(p.push("event: a\ndata: 1\n")).toEqual([]);
    expect(p.push("\n")).toEqual([{ event: "a", data: "1" }]);
  });

  it("handles CRLF line endings", () => {
    expect(parseAll(["event: a\r\ndata: 1\r\n\r\n"])).toEqual([{ event: "a", data: "1" }]);
  });

  it("handles CRLF split between CR and LF", () => {
    expect(parseAll(["event: a\r", "\ndata: 1\r", "\n\r", "\n"])).toEqual([{ event: "a", data: "1" }]);
  });

  it("handles bare CR line endings", () => {
    expect(parseAll(["event: a\rdata: 1\r\r"])).toEqual([{ event: "a", data: "1" }]);
  });

  it("joins multi-line data with newlines", () => {
    expect(parseAll(["data: one\ndata: two\ndata: three\n\n"])).toEqual([{ event: "message", data: "one\ntwo\nthree" }]);
  });

  it("ignores comments, including keep-alives", () => {
    expect(parseAll([": keep-alive\n\n", ": c\nevent: a\ndata: 1\n\n"])).toEqual([{ event: "a", data: "1" }]);
  });

  it("strips only one leading space from values", () => {
    expect(parseAll(["data:  two spaces\n\n", "data:nospace\n\n"]).map((e) => e.data)).toEqual([" two spaces", "nospace"]);
  });

  it("keeps colons inside values", () => {
    expect(parseAll(["data: a: b\n\n"])[0]?.data).toBe("a: b");
  });

  it("handles an empty data line as an empty string", () => {
    expect(parseAll(["data:\n\n"])).toEqual([{ event: "message", data: "" }]);
  });

  it("does not leak the event name into the next event", () => {
    const out = parseAll(["event: a\ndata: 1\n\ndata: 2\n\n"]);
    expect(out.map((e) => e.event)).toEqual(["a", "message"]);
  });

  it("flushes a final event with no trailing blank line on end()", () => {
    expect(parseAll(["event: done\ndata: {}"])).toEqual([{ event: "done", data: "{}" }]);
  });

  it("drops an event that has no data", () => {
    expect(parseAll(["event: a\n\n"])).toEqual([]);
  });

  it("ignores unknown fields and strips a BOM", () => {
    expect(parseAll(["﻿retry: 5\nevent: a\ndata: 1\n\n"])).toEqual([{ event: "a", data: "1" }]);
  });

  it("records id", () => {
    expect(parseAll(["id: 7\ndata: x\n\n"])[0]?.id).toBe("7");
  });

  it("gives the same result when fed one character at a time", () => {
    const src = ': c\r\nevent: token\r\ndata: {"text":"a\\nb"}\r\n\r\nevent: done\ndata: 1\ndata: 2\n\n';
    expect(parseAll([...src])).toEqual(parseAll([src]));
  });
});

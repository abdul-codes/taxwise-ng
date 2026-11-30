import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ev, jsonResponse, sseResponse } from "@/test/utils";
import { useAskStream } from "./useAskStream";

const citation = { act: "Nigeria Tax Act 2025", section: "30", quote: "q", section_key: "nta-2025-s30" };
const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("useAskStream", () => {
  it("streams tokens, then citations, then done", async () => {
    fetchMock.mockResolvedValueOnce(
      sseResponse([
        ev("token", { text: "Hello " }),
        ev("token", { text: "world." }),
        ev("citations", { citations: [citation], confidence: "high" }),
        ev("done", { query_id: 5 }),
      ]),
    );
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("What is tax?"));
    expect(result.current.state).toMatchObject({
      status: "done",
      text: "Hello world.",
      confidence: "high",
      queryId: 5,
      searching: false,
    });
    expect(result.current.state.citations).toEqual([citation]);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/ask");
    expect(JSON.parse(init.body)).toEqual({ question: "What is tax?" });
  });

  it("handles events split across chunks", async () => {
    const full = ev("token", { text: "split" }) + ev("citations", { citations: [], confidence: "low" }) + ev("done", { query_id: 1 });
    fetchMock.mockResolvedValueOnce(sseResponse([full.slice(0, 10), full.slice(10, 40), full.slice(40)]));
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("abc"));
    expect(result.current.state.text).toBe("split");
    expect(result.current.state.status).toBe("done");
    expect(result.current.state.confidence).toBe("low");
  });

  it("is in searching state before the first token, and in checking after the citations event", async () => {
    let controller!: ReadableStreamDefaultController<Uint8Array>;
    const enc = new TextEncoder();
    const body = new ReadableStream<Uint8Array>({ start: (c) => (controller = c) });
    fetchMock.mockResolvedValueOnce(new Response(body, { headers: { "Content-Type": "text/event-stream" } }));
    const { result } = renderHook(() => useAskStream());
    let p!: Promise<void>;
    act(() => {
      p = result.current.ask("abc");
    });
    expect(result.current.state).toMatchObject({ status: "streaming", searching: true });
    await act(async () => controller.enqueue(enc.encode(ev("token", { text: "x" }))));
    await waitFor(() => expect(result.current.state.searching).toBe(false));
    await act(async () => controller.enqueue(enc.encode(ev("citations", { citations: [citation], confidence: "medium" }))));
    await waitFor(() => expect(result.current.state.status).toBe("checking"));
    await act(async () => {
      controller.enqueue(enc.encode(ev("done", { query_id: 2 })));
      controller.close();
      await p;
    });
    expect(result.current.state.status).toBe("done");
  });

  it("falls back to stream=false when the response is not an event stream", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ nope: true }))
      .mockResolvedValueOnce(jsonResponse({ answer: "Full answer", citations: [citation], confidence: "medium", query_id: 9 }));
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("abc"));
    expect(fetchMock.mock.calls[1]![0]).toBe("/api/ask?stream=false");
    expect(result.current.state).toMatchObject({ status: "done", text: "Full answer", confidence: "medium", queryId: 9 });
  });

  it("falls back when the stream fails before the first token", async () => {
    fetchMock
      .mockResolvedValueOnce(sseResponse([], { failAfter: true }))
      .mockResolvedValueOnce(jsonResponse({ answer: "Recovered", citations: [], confidence: "low", query_id: 3 }));
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("abc"));
    expect(result.current.state.text).toBe("Recovered");
    expect(result.current.state.status).toBe("done");
  });

  it("errors, without fallback, when the stream fails after text started", async () => {
    fetchMock.mockResolvedValueOnce(sseResponse([ev("token", { text: "partial" })], { failAfter: true }));
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("abc"));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(result.current.state).toMatchObject({ status: "error", errorKind: "stream", text: "partial" });
  });

  it("shows the friendly message on 429", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "Slow down, please." }, 429, { "Retry-After": "1800" }));
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("abc"));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(result.current.state).toMatchObject({
      status: "error",
      errorKind: "rate_limit",
      error: "Slow down, please.",
      retryAfter: 1800,
    });
  });

  it("handles the SSE error event", async () => {
    fetchMock.mockResolvedValueOnce(sseResponse([ev("token", { text: "x" }), ev("error", { message: "Model failed" })]));
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("abc"));
    expect(result.current.state).toMatchObject({ status: "error", error: "Model failed" });
  });

  it("reports 503 as unavailable and retry re-asks", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "down" }, 503));
    const { result } = renderHook(() => useAskStream());
    await act(() => result.current.ask("abc"));
    expect(result.current.state).toMatchObject({ status: "error", errorKind: "unavailable" });
    fetchMock.mockResolvedValueOnce(sseResponse([ev("token", { text: "ok" }), ev("done", { query_id: 1 })]));
    await act(async () => result.current.retry());
    await waitFor(() => expect(result.current.state.status).toBe("done"));
  });

  it("aborts the previous request on a new question and on unmount", async () => {
    const signals: AbortSignal[] = [];
    fetchMock.mockImplementation((_url: string, init: RequestInit) => {
      signals.push(init.signal!);
      return new Promise<Response>((_res, rej) => {
        init.signal!.addEventListener("abort", () => rej(new DOMException("Aborted", "AbortError")));
      });
    });
    const { result, unmount } = renderHook(() => useAskStream());
    act(() => void result.current.ask("first"));
    act(() => void result.current.ask("second"));
    expect(signals[0]!.aborted).toBe(true);
    expect(signals[1]!.aborted).toBe(false);
    unmount();
    expect(signals[1]!.aborted).toBe(true);
    // an aborted request never turns into an error state
    await Promise.resolve();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

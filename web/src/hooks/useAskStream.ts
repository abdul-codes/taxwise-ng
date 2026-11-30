import { useCallback, useEffect, useReducer, useRef } from "react";
import { API_BASE, ApiError, askNonStreaming, errorFromResponse } from "@/lib/api";
import { createSseParser, type SseEvent } from "@/lib/parseSse";
import type { Citation, Confidence } from "@/lib/types";

export type AskStatus = "idle" | "streaming" | "checking" | "done" | "error";
export type AskErrorKind = "rate_limit" | "unavailable" | "invalid" | "network" | "stream";

/** Time without a new token after which we assume the text is finished. */
export const CHECKING_IDLE_MS = 600;

export interface AskState {
  status: AskStatus;
  question: string;
  /** True from submit until the first token (or fallback answer) arrives. */
  searching: boolean;
  text: string;
  citations: Citation[];
  confidence: Confidence | null;
  queryId: number | null;
  error: string | null;
  errorKind: AskErrorKind | null;
  retryAfter: number | null;
}

type Action =
  | { type: "start"; question: string }
  | { type: "token"; text: string }
  | { type: "pause" }
  | { type: "citations"; citations: Citation[]; confidence: Confidence }
  | { type: "done"; queryId: number | null }
  | { type: "full"; text: string; citations: Citation[]; confidence: Confidence; queryId: number | null }
  | { type: "fail"; message: string; kind: AskErrorKind; retryAfter?: number | null }
  | { type: "reset" };

export const initialAskState: AskState = {
  status: "idle",
  question: "",
  searching: false,
  text: "",
  citations: [],
  confidence: null,
  queryId: null,
  error: null,
  errorKind: null,
  retryAfter: null,
};

export function askReducer(state: AskState, action: Action): AskState {
  switch (action.type) {
    case "start":
      return { ...initialAskState, status: "streaming", searching: true, question: action.question };
    case "token":
      return { ...state, status: "streaming", searching: false, text: state.text + action.text };
    case "pause":
      return state.status === "streaming" && !state.searching ? { ...state, status: "checking" } : state;
    case "citations":
      return { ...state, citations: action.citations, confidence: action.confidence, status: "checking", searching: false };
    case "done":
      return { ...state, status: "done", searching: false, queryId: action.queryId };
    case "full":
      return {
        ...state,
        status: "done",
        searching: false,
        text: action.text,
        citations: action.citations,
        confidence: action.confidence,
        queryId: action.queryId,
      };
    case "fail":
      return {
        ...state,
        status: "error",
        searching: false,
        error: action.message,
        errorKind: action.kind,
        retryAfter: action.retryAfter ?? null,
      };
    case "reset":
      return initialAskState;
  }
}

function kindFor(status: number): AskErrorKind {
  if (status === 429) return "rate_limit";
  if (status === 422) return "invalid";
  if (status === 0) return "network";
  return "unavailable";
}

function isAbort(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

function asRecord(raw: string): Record<string, unknown> | null {
  try {
    const v: unknown = JSON.parse(raw);
    return v && typeof v === "object" ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

export interface UseAskStream {
  state: AskState;
  ask: (question: string) => Promise<void>;
  retry: () => void;
  reset: () => void;
}

export function useAskStream(): UseAskStream {
  const [state, dispatch] = useReducer(askReducer, initialAskState);
  const controllerRef = useRef<AbortController | null>(null);
  const idleRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastQuestion = useRef("");

  const clearIdle = () => {
    if (idleRef.current) clearTimeout(idleRef.current);
    idleRef.current = null;
  };

  const cancel = useCallback(() => {
    clearIdle();
    controllerRef.current?.abort();
    controllerRef.current = null;
  }, []);

  useEffect(() => cancel, [cancel]);

  const ask = useCallback(
    async (question: string) => {
      cancel();
      const controller = new AbortController();
      controllerRef.current = controller;
      const { signal } = controller;
      lastQuestion.current = question;
      dispatch({ type: "start", question });

      const failWith = (err: unknown) => {
        if (isAbort(err) || signal.aborted) return;
        if (err instanceof ApiError) {
          dispatch({ type: "fail", message: err.detail, kind: kindFor(err.status), retryAfter: err.retryAfter });
        } else {
          dispatch({ type: "fail", message: "Something went wrong. Please try again.", kind: "stream" });
        }
      };

      const fallback = async () => {
        try {
          const r = await askNonStreaming(question, signal);
          if (signal.aborted) return;
          dispatch({ type: "full", text: r.answer, citations: r.citations, confidence: r.confidence, queryId: r.query_id });
        } catch (err) {
          failWith(err);
        }
      };

      let gotToken = false;
      let finished = false;

      const handle = (ev: SseEvent): void => {
        const data = asRecord(ev.data);
        if (ev.event === "token") {
          const text = data && typeof data.text === "string" ? data.text : "";
          if (!text) return;
          gotToken = true;
          dispatch({ type: "token", text });
          clearIdle();
          idleRef.current = setTimeout(() => dispatch({ type: "pause" }), CHECKING_IDLE_MS);
        } else if (ev.event === "citations") {
          clearIdle();
          const citations = data && Array.isArray(data.citations) ? (data.citations as Citation[]) : [];
          const confidence: Confidence =
            data?.confidence === "high" || data?.confidence === "medium" ? data.confidence : "low";
          dispatch({ type: "citations", citations, confidence });
        } else if (ev.event === "done") {
          clearIdle();
          finished = true;
          dispatch({ type: "done", queryId: data && typeof data.query_id === "number" ? data.query_id : null });
        } else if (ev.event === "error") {
          clearIdle();
          finished = true;
          const message = data && typeof data.message === "string" ? data.message : "The answer could not be completed.";
          dispatch({ type: "fail", message, kind: "stream" });
        }
      };

      let res: Response;
      try {
        res = await fetch(`${API_BASE}/ask`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
          body: JSON.stringify({ question }),
          signal,
        });
      } catch (err) {
        if (isAbort(err) || signal.aborted) return;
        return fallback();
      }

      if (!res.ok) {
        if (signal.aborted) return;
        failWith(await errorFromResponse(res));
        return;
      }

      const type = res.headers.get("Content-Type") ?? "";
      if (!type.includes("text/event-stream") || !res.body) return fallback();

      const parser = createSseParser();
      const decoder = new TextDecoder();
      const reader = res.body.getReader();
      try {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          for (const ev of parser.push(decoder.decode(value, { stream: true }))) handle(ev);
          if (finished) break;
        }
        if (!finished) {
          for (const ev of parser.push(decoder.decode())) handle(ev);
          for (const ev of parser.end()) handle(ev);
        }
      } catch (err) {
        clearIdle();
        if (isAbort(err) || signal.aborted) return;
        if (!gotToken) return fallback();
        dispatch({ type: "fail", message: "The connection was interrupted before the answer finished.", kind: "stream" });
        return;
      }

      clearIdle();
      if (signal.aborted) return;
      if (!finished) {
        if (!gotToken) return fallback();
        dispatch({ type: "fail", message: "The connection ended before the answer finished.", kind: "stream" });
      }
      void reader.cancel().catch(() => {});
    },
    [cancel],
  );

  const retry = useCallback(() => {
    if (lastQuestion.current) void ask(lastQuestion.current);
  }, [ask]);

  const reset = useCallback(() => {
    cancel();
    dispatch({ type: "reset" });
  }, [cancel]);

  return { state, ask, retry, reset };
}

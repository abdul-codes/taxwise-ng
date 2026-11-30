import type {
  AskResponse,
  CalculateRequest,
  CalculateResponse,
  SectionDetail,
  SourcesResponse,
} from "./types";

export const API_BASE: string = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api";

export class ApiError extends Error {
  status: number;
  detail: string;
  retryAfter: number | null;

  constructor(status: number, detail: string, retryAfter: number | null = null) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.retryAfter = retryAfter;
  }
}

function detailToString(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : null))
      .filter((m): m is string => Boolean(m));
    if (msgs.length) return msgs.join("; ");
  }
  return fallback;
}

export async function errorFromResponse(res: Response): Promise<ApiError> {
  let detail = `Request failed (${res.status})`;
  try {
    const body: unknown = await res.json();
    if (body && typeof body === "object" && "detail" in body) {
      detail = detailToString((body as { detail: unknown }).detail, detail);
    }
  } catch {
    /* body was not JSON */
  }
  const ra = Number(res.headers.get("Retry-After"));
  return new ApiError(res.status, detail, Number.isFinite(ra) && ra > 0 ? ra : null);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, "Could not reach the server. Check your connection and try again.");
  }
  if (!res.ok) throw await errorFromResponse(res);
  return (await res.json()) as T;
}

function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export const askNonStreaming = (question: string, signal?: AbortSignal) =>
  postJson<AskResponse>("/ask?stream=false", { question }, signal);

export const calculateTax = (body: CalculateRequest) => postJson<CalculateResponse>("/calculate", body);

export const getSources = () => request<SourcesResponse>("/sources");

export const getSection = (key: string) => request<SectionDetail>(`/sections/${encodeURIComponent(key)}`);

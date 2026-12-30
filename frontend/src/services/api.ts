// Central Axios client for the VentureX FastAPI backend.
//
// VITE_API_BASE_URL may be set to the backend origin (http://localhost:8000)
// or to the full API root (http://localhost:8000/api). Without it, requests go
// to the relative /api path handled by the Vite dev proxy.

import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

import type { ApiEnvelope } from "@/types/api";

const configured = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

export const API_BASE_URL = configured
  ? `${configured.replace(/\/+$/, "").replace(/\/api$/, "")}/api`
  : "/api";

export const http = axios.create({
  baseURL: API_BASE_URL,
  // Long enough for a slow analytics query or a waking free-plan instance.
  timeout: 35000,
  // Send the HttpOnly session cookie with every request.
  withCredentials: true,
  headers: { Accept: "application/json" },
});

const CSRF_COOKIE_NAME =
  (import.meta.env.VITE_CSRF_COOKIE_NAME as string | undefined)?.trim() || "venturex_csrf";
const SAFE_METHODS = new Set(["get", "head", "options"]);

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const item = part.trim();
    if (item.startsWith(prefix)) {
      return decodeURIComponent(item.slice(prefix.length));
    }
  }
  return null;
}

// Echo the CSRF cookie in a header for every state-changing request. The
// backend rejects cookie-authenticated writes that do not carry it.
http.interceptors.request.use((config) => {
  const method = (config.method ?? "get").toLowerCase();
  if (!SAFE_METHODS.has(method)) {
    const csrf = readCookie(CSRF_COOKIE_NAME);
    if (csrf) {
      config.headers.set("X-CSRF-Token", csrf);
    }
  }
  return config;
});

// The dev stack restarts independently (uvicorn drops its socket for a second
// on every backend save, and the browser can load the page before the API port
// is open). Without a retry, one such blip leaves every card stuck in an error
// state until the page is reloaded by hand.
// Four attempts with growing delays cover a short gateway restart and the
// first seconds of a sleeping instance waking up.
const MAX_ATTEMPTS = 4;
const RETRY_DELAY_MS = [600, 1800, 4000];
const RETRYABLE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
// Statuses a proxy/gateway itself produces when it cannot reach the API.
const GATEWAY_STATUSES = new Set([502, 503, 504]);

export const API_UNREACHABLE_MESSAGE = `Cannot reach the VentureX API at ${API_BASE_URL}. Start the FastAPI backend and retry.`;

type RetryConfig = InternalAxiosRequestConfig & { __attempt?: number };

/** True when the API returned one of its own JSON error envelopes. */
function hasApiErrorBody(data: unknown): boolean {
  return typeof data === "object" && data !== null && "success" in (data as Record<string, unknown>);
}

/**
 * True when the backend could not answer at all. That covers a dropped socket
 * (no response at all) and the dev proxy answering on the API's behalf:
 * - 502/503/504 are gateway failures by definition.
 * - 500 is ambiguous, but the Vite proxy replies `text/plain` with an empty
 *   body when the target refuses the connection, whereas the FastAPI app always
 *   answers with a JSON envelope. A JSON body therefore means the API did reply
 *   and the error is a real application error, not an unreachable backend.
 */
function isUnreachable(error: AxiosError): boolean {
  const status = error.response?.status;
  if (status === undefined) return true;
  // A gateway error that still carries the FastAPI JSON envelope came from the
  // application itself (for example a database error on 503). Show its
  // message instead of replacing it with the generic "unreachable" text.
  if (hasApiErrorBody(error.response?.data)) return false;
  if (GATEWAY_STATUSES.has(status)) return true;
  if (status === 500) return true;
  return false;
}

function isRetryable(error: AxiosError, config: RetryConfig | undefined): boolean {
  const method = (config?.method ?? "get").toUpperCase();
  if (!RETRYABLE_METHODS.has(method)) return false;
  return isUnreachable(error);
}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

http.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (axios.isAxiosError(error)) {
      const config = error.config as RetryConfig | undefined;
      const signal = config?.signal as AbortSignal | undefined;
      const attempt = config?.__attempt ?? 0;
      const cancelled = error.code === "ERR_CANCELED" || signal?.aborted === true;

      if (
        config &&
        !cancelled &&
        isRetryable(error, config) &&
        attempt < MAX_ATTEMPTS - 1
      ) {
        await sleep(RETRY_DELAY_MS[Math.min(attempt, RETRY_DELAY_MS.length - 1)]);
        if (signal?.aborted) {
          return Promise.reject(new Error("Request cancelled."));
        }
        config.__attempt = attempt + 1;
        return http.request(config);
      }

      if (!cancelled && isUnreachable(error)) {
        return Promise.reject(new Error(API_UNREACHABLE_MESSAGE));
      }

      const body = error.response?.data as
        | { error?: { message?: string }; detail?: unknown }
        | undefined;
      const detail = typeof body?.detail === "string" ? body.detail : undefined;
      let message = body?.error?.message ?? detail ?? error.message;
      if (error.response?.status === 429 && error.response.headers?.["retry-after"]) {
        message = `${message} Wait ${error.response.headers["retry-after"]} seconds.`;
      }
      if (error.response?.status === 401 && !String(config?.url ?? "").includes("/auth/login")) {
        if (typeof window !== "undefined") {
          window.dispatchEvent(new Event("venturex:unauthorized"));
        }
      }
      return Promise.reject(new Error(message));
    }
    return Promise.reject(error instanceof Error ? error : new Error(String(error)));
  }
);

export async function postJson<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal
): Promise<T> {
  const response = await http.post<ApiEnvelope<T>>(path, body, { signal });
  return response.data.data;
}

export async function getJson<T>(
  path: string,
  params?: Record<string, unknown>,
  signal?: AbortSignal
): Promise<T> {
  const response = await http.get<ApiEnvelope<T>>(path, { params, signal });
  return response.data.data;
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Unexpected error while contacting the API.";
}

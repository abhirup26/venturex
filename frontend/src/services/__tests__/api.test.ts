import { afterEach, describe, expect, it } from "vitest";
import { AxiosError } from "axios";
import type { AxiosRequestConfig, AxiosResponse, InternalAxiosRequestConfig } from "axios";

import { getJson, http } from "@/services/api";

function captureAdapter() {
  const calls: InternalAxiosRequestConfig[] = [];
  const original = http.defaults.adapter;
  http.defaults.adapter = async (config: InternalAxiosRequestConfig): Promise<AxiosResponse> => {
    calls.push(config);
    return {
      data: { success: true, data: null },
      status: 200,
      statusText: "OK",
      headers: {},
      config,
    };
  };
  return {
    calls,
    restore: () => {
      http.defaults.adapter = original;
    },
  };
}

describe("API client CSRF handling", () => {
  afterEach(() => {
    document.cookie = "venturex_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("echoes the CSRF cookie on state-changing requests", async () => {
    document.cookie = "venturex_csrf=csrf-value-123; path=/";
    http.defaults.headers.common["X-CSRF-Token"] = undefined as unknown as string;
    const capture = captureAdapter();
    try {
      await http.put("/settings", { business_profile: { business_name: "Test" } }, {
        adapter: http.defaults.adapter,
      } as AxiosRequestConfig);
      expect(capture.calls.length).toBe(1);
      expect(capture.calls[0].headers.get("X-CSRF-Token")).toBe("csrf-value-123");
    } finally {
      capture.restore();
    }
  });

  it("does not add the CSRF header to GET requests", async () => {
    document.cookie = "venturex_csrf=csrf-value-123; path=/";
    const capture = captureAdapter();
    try {
      await http.get("/settings", { adapter: http.defaults.adapter } as AxiosRequestConfig);
      expect(capture.calls.length).toBe(1);
      expect(capture.calls[0].headers.get("X-CSRF-Token")).toBeFalsy();
    } finally {
      capture.restore();
    }
  });
});

describe("API client error messages", () => {
  it("shows a JSON 503 application error instead of retrying it as unreachable", async () => {
    const original = http.defaults.adapter;
    let calls = 0;
    http.defaults.adapter = async (config: InternalAxiosRequestConfig): Promise<AxiosResponse> => {
      calls += 1;
      throw new AxiosError(
        "Request failed with status code 503",
        "ERR_BAD_RESPONSE",
        config,
        undefined,
        {
          data: {
            success: false,
            data: null,
            error: { code: "database_error", message: "The database could not complete this request." },
          },
          status: 503,
          statusText: "Service Unavailable",
          headers: {},
          config,
        }
      );
    };
    try {
      await expect(getJson("/marketing/customer-segments")).rejects.toThrow(
        "The database could not complete this request."
      );
      expect(calls).toBe(1);
    } finally {
      http.defaults.adapter = original;
    }
  });
});

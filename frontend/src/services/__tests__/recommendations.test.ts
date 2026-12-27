import { describe, expect, it, vi } from "vitest";

const { postMock, getJsonMock } = vi.hoisted(() => ({
  postMock: vi.fn(),
  getJsonMock: vi.fn(),
}));

vi.mock("../api", () => ({
  http: { post: postMock },
  getJson: getJsonMock,
}));

import { generateRecommendations } from "@/services/recommendations";

describe("recommendations service", () => {
  it("calls POST /recommendations/generate with query parameters", async () => {
    postMock.mockResolvedValue({
      data: { data: { recommendations: [], summary: null } },
    });
    const controller = new AbortController();

    const result = await generateRecommendations(
      { start_date: "2026-01-01", end_date: "2026-06-30" },
      controller.signal
    );

    expect(postMock).toHaveBeenCalledWith("/recommendations/generate", null, {
      params: { start_date: "2026-01-01", end_date: "2026-06-30" },
      signal: controller.signal,
    });
    expect(result).toEqual({ recommendations: [], summary: null });
  });
});

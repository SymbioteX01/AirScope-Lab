import { describe, expect, it, vi } from "vitest";
import { AirScopeApiClient, ApiClientError, isAbortError } from "../api/client";

describe("AirScopeApiClient", () => {
  it("parses valid APIEnvelope responses and routes hours vs days date parameters", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        status: "ok",
        data: [],
        meta: { page: 1, limit: 100, found: 0, returned: 0, pages_fetched: 1, truncated: false },
        provenance: null,
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const client = new AirScopeApiClient("http://localhost:8000");

    await client.listMeasurements(501, {
      data: "hours",
      datetime_from: "2026-11-01T00:00:00Z",
      date_from: "2026-11-01",
    });
    const hoursUrl = String(fetchMock.mock.calls[0][0]);
    expect(hoursUrl).toContain("data=hours");
    expect(hoursUrl).toContain("datetime_from=2026-11-01T00%3A00%3A00Z");
    expect(hoursUrl).not.toContain("date_from=");

    await client.listMeasurements(501, {
      data: "days",
      datetime_from: "2026-11-01T00:00:00Z",
      date_from: "2026-11-01",
    });
    const daysUrl = String(fetchMock.mock.calls[1][0]);
    expect(daysUrl).toContain("data=days");
    expect(daysUrl).toContain("date_from=2026-11-01");
    expect(daysUrl).not.toContain("datetime_from=");

    vi.unstubAllGlobals();
  });

  it("maps FastAPI ErrorEnvelope responses into structured ApiClientError", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 503,
      json: async () => ({
        status: "error",
        error_code: "configuration_error",
        message: "OPENAQ_API_KEY is not configured on the backend server.",
        details: {},
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const client = new AirScopeApiClient("http://localhost:8000");
    await expect(client.listLocations({ preset: "pune" })).rejects.toMatchObject({
      name: "ApiClientError",
      statusCode: 503,
      errorCode: "configuration_error",
      isNetworkError: false,
    });

    vi.unstubAllGlobals();
  });

  it("maps unreachable backend network failures cleanly and preserves AbortError", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);

    const client = new AirScopeApiClient("http://localhost:8000");
    try {
      await client.getHealth();
      expect.fail("Expected network failure");
    } catch (err) {
      expect(err).toBeInstanceOf(ApiClientError);
      expect((err as ApiClientError).isNetworkError).toBe(true);
      expect((err as ApiClientError).errorCode).toBe("backend_unreachable");
    }

    const abortMock = vi.fn().mockRejectedValue(new DOMException("Aborted", "AbortError"));
    vi.stubGlobal("fetch", abortMock);
    try {
      await client.getHealth();
      expect.fail("Expected AbortError");
    } catch (err) {
      expect(isAbortError(err)).toBe(true);
    }

    vi.unstubAllGlobals();
  });
});

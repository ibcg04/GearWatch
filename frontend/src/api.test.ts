import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, formatMoney, getJson, query } from "./api";

afterEach(() => vi.unstubAllGlobals());

function stubFetch(impl: () => Promise<Response>) {
  const fn = vi.fn((_url: string) => impl());
  vi.stubGlobal("fetch", fn);
  return fn;
}

describe("getJson", () => {
  it("uses the /api prefix and returns the body", async () => {
    const fn = stubFetch(async () => new Response(JSON.stringify({ ok: 1 }), { status: 200 }));
    expect(await getJson("/facets")).toEqual({ ok: 1 });
    expect(fn.mock.calls[0][0]).toBe("/api/facets");
  });

  it.each([
    [404, "not_found"],
    [422, "bad_request"],
    [503, "unavailable"],
    [500, "unavailable"],
  ])("maps %i to %s", async (status, kind) => {
    stubFetch(async () => new Response("{}", { status }));
    await expect(getJson("/x")).rejects.toMatchObject({ kind });
  });

  it("maps network errors to unavailable", async () => {
    stubFetch(async () => {
      throw new TypeError("network");
    });
    const err = await getJson("/x").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).kind).toBe("unavailable");
  });
});

describe("helpers", () => {
  it("query skips empty values", () => {
    expect(query({ q: "boss", brand: "", min_price: null, offset: 0 })).toBe("?q=boss&offset=0");
    expect(query({})).toBe("");
  });

  it("formatMoney keeps the string as is", () => {
    expect(formatMoney("90.10", "USD")).toBe("$90.10");
    expect(formatMoney("3.00", "EUR")).toBe("3.00 EUR");
  });
});

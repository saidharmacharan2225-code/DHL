import { api, ApiError, qs, tokenStore } from "./api";

describe("api client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    tokenStore.clear();
  });

  it("sends the bearer token and parses JSON", async () => {
    tokenStore.set("abc");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200 }));
    await expect(api("/thing")).resolves.toEqual({ ok: 1 });
    const headers = fetchMock.mock.calls[0][1]!.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer abc");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/thing");
  });

  it("turns the API error envelope into a readable ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "validation_error", message: [{ field: "email", message: "bad" }] } }), {
        status: 422,
        headers: { "X-Request-ID": "r1" },
      }),
    );
    const err = (await api("/x").catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(422);
    expect(err.message).toBe("email: bad");
    expect(err.requestId).toBe("r1");
  });

  it("reports a network failure clearly", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("fail"));
    await expect(api("/x")).rejects.toThrow("Cannot reach the Sentinel API");
  });

  it("builds query strings without empty values", () => {
    expect(qs({ a: 1, b: "", c: null, d: "x y" })).toBe("?a=1&d=x+y");
    expect(qs({})).toBe("");
  });
});

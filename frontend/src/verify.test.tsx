import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { session } from "./api";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

function stub(handler: (url: string, method: string, body?: string) => [number, unknown]) {
  const calls: { url: string; method: string; body?: string }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ url, method, body: init?.body as string | undefined });
      const [status, body] = handler(url, method, init?.body as string | undefined);
      return new Response(status === 204 ? null : JSON.stringify(body), { status });
    }),
  );
  return calls;
}

const renderAt = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

describe("verify page", () => {
  it("sends the token once and confirms", async () => {
    const calls = stub((url) =>
      url.endsWith("/auth/verify") ? [200, { email_verified: true }] : [404, {}]);
    renderAt("/verify?token=abc");
    expect(await screen.findByText(/Correo verificado/)).toBeTruthy();
    const posts = calls.filter((c) => c.url.endsWith("/auth/verify"));
    expect(posts).toHaveLength(1);
    expect(JSON.parse(posts[0].body!)).toEqual({ token: "abc" });
  });

  it("shows the uniform error", async () => {
    stub(() => [400, { detail: "token inválido o caducado" }]);
    renderAt("/verify?token=viejo");
    expect((await screen.findByRole("alert")).textContent).toBe("token inválido o caducado");
  });
});

describe("verify banner", () => {
  it("appears for unverified users and resends", async () => {
    session.set("tok");
    const calls = stub((url, method) => {
      if (url.endsWith("/me")) return [200, { id: 1, email: "a@b.co", created_at: "", email_verified: false }];
      if (url.endsWith("/auth/verify/resend") && method === "POST") return [204, null];
      if (url.includes("/products")) return [200, { items: [], total: 0, limit: 24, offset: 0 }];
      if (url.endsWith("/facets")) return [200, { brands: [], categories: [] }];
      return [404, {}];
    });
    renderAt("/");
    fireEvent.click(await screen.findByText("Reenviar enlace"));
    expect(await screen.findByText(/Te enviamos un nuevo enlace/)).toBeTruthy();
    expect(calls.some((c) => c.url.endsWith("/auth/verify/resend"))).toBe(true);
  });

  it("is hidden for verified users", async () => {
    session.set("tok");
    stub((url) => {
      if (url.endsWith("/me")) return [200, { id: 1, email: "a@b.co", created_at: "", email_verified: true }];
      if (url.includes("/products")) return [200, { items: [], total: 0, limit: 24, offset: 0 }];
      if (url.endsWith("/facets")) return [200, { brands: [], categories: [] }];
      return [404, {}];
    });
    renderAt("/");
    await screen.findByText("No hay productos con esos filtros.");
    expect(screen.queryByText("Reenviar enlace")).toBeNull();
  });
});

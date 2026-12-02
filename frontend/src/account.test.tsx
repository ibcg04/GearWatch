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

type Call = { method: string; url: string; body?: string; auth?: string };

function stub(handler: (c: Call) => [number, unknown]) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const headers = (init?.headers ?? {}) as Record<string, string>;
      const call = { method: init?.method ?? "GET", url, body: init?.body as string | undefined,
                     auth: headers.Authorization };
      calls.push(call);
      const [status, body] = handler(call);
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

describe("login", () => {
  it("stores the token in sessionStorage and shows favorites", async () => {
    const calls = stub(({ url }) => {
      if (url.endsWith("/auth/login")) return [200, { token: "tok-1" }];
      if (url.includes("/me/watches")) return [200, { items: [], total: 0, limit: 100, offset: 0 }];
      return [404, {}];
    });
    renderAt("/login");
    fireEvent.change(screen.getByLabelText("Correo"), { target: { value: "a@b.co" } });
    fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: "x" } });
    fireEvent.click(screen.getByText("Entrar", { selector: "button" }));
    expect(await screen.findByText("Aún no sigues ningún producto.")).toBeTruthy();
    expect(session.get()).toBe("tok-1");
    expect(calls.at(-1)!.auth).toBe("Bearer tok-1");
    expect(screen.getByText("Salir")).toBeTruthy();
  });

  it("shows the server message on failure", async () => {
    stub(() => [401, { detail: "credenciales inválidas" }]);
    renderAt("/login");
    fireEvent.change(screen.getByLabelText("Correo"), { target: { value: "a@b.co" } });
    fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: "x" } });
    fireEvent.click(screen.getByText("Entrar", { selector: "button" }));
    expect((await screen.findByRole("alert")).textContent).toBe("credenciales inválidas");
    expect(session.get()).toBeNull();
  });

  it("redirects favorites to login without a session and clears it on 401", async () => {
    stub(() => [401, { detail: "no autenticado" }]);
    renderAt("/watches");
    expect(await screen.findByText("Iniciar sesión", { selector: "h1" })).toBeTruthy();
    cleanup();
    session.set("viejo");
    renderAt("/watches");
    // token caducado: se borra y se vuelve al inicio de sesión
    expect(await screen.findByText("Iniciar sesión", { selector: "h1" })).toBeTruthy();
    expect(session.get()).toBeNull();
  });
});

describe("follow", () => {
  it("sends the target price with the base currency", async () => {
    session.set("tok");
    const product = { id: 7, name: "Boss DS-1", brand: "Boss", model: "DS-1", category: null,
      description: null, image_url: null, created_at: "2026-01-01T00:00:00Z", best_offer: null,
      offers_count: 0, stores_count: 0 };
    const calls = stub(({ url, method }) => {
      if (url.endsWith("/comparison")) return [200, { product, currency: "USD", offers: [], other_currency_offers: [] }];
      if (url.endsWith("/history")) return [200, { product_id: 7, currency: null, series: [] }];
      if (url.endsWith("/price-stats")) return [200, { product_id: 7, stats: [] }];
      if (method === "PUT") return [200, {}];
      return [404, {}];
    });
    renderAt("/products/7");
    fireEvent.change(await screen.findByLabelText("Precio objetivo (USD)"), { target: { value: "80.50" } });
    fireEvent.click(screen.getByText("Seguir"));
    expect(await screen.findByText("Te avisaremos si baja a 80.50 USD o menos.")).toBeTruthy();
    const put = calls.find((c) => c.method === "PUT")!;
    expect(put.url).toBe("/api/me/watches/7");
    expect(JSON.parse(put.body!)).toEqual({ target_price: "80.50", currency: "USD" });
  });
});

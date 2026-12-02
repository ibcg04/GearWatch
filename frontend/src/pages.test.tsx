import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { makeScale, stepPath } from "./components/PriceChart";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

type Routes = Record<string, unknown | number>;

/** fetch simulado: busca la ruta sin query; un número es un código de error. */
function stubApi(routes: Routes) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      const path = url.replace(/^\/api/, "").split("?")[0];
      const body = routes[path];
      if (body === undefined) return new Response("{}", { status: 404 });
      if (typeof body === "number") return new Response("{}", { status: body });
      return new Response(JSON.stringify(body), { status: 200 });
    }),
  );
  return calls;
}

let location = "";
function Spy() {
  const loc = useLocation();
  location = loc.pathname + loc.search;
  return null;
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <Spy />
    </MemoryRouter>,
  );
}

const STORE = { id: 1, slug: "importmusic-ec", name: "Import Music" };
const PRODUCT = {
  id: 7, name: "Boss DS-1", brand: "Boss", model: "DS-1", category: null, description: null,
  image_url: null, created_at: "2026-01-01T00:00:00Z", offers_count: 2, stores_count: 2,
  best_offer: { current_price: "90.10", currency: "USD", in_stock: true, store_slug: "importmusic-ec" },
};
const FACETS = { brands: [{ name: "Boss", count: 3 }], categories: [{ name: "pedales", count: 5 }] };
const page = <T,>(items: T[], total = items.length) => ({ items, total, limit: 24, offset: 0 });

describe("Catalog", () => {
  it("renders products with string prices and paginates", async () => {
    const calls = stubApi({ "/products": page([PRODUCT], 30), "/facets": FACETS });
    renderAt("/");
    expect(await screen.findByText("Boss DS-1")).toBeTruthy();
    expect(screen.getByText("$90.10")).toBeTruthy();
    expect(screen.getByText("30 productos")).toBeTruthy();
    fireEvent.click(screen.getByText("Siguiente"));
    expect(location).toBe("/?page=2");
    await screen.findByText("Página 2 de 2");
    expect(calls.some((c) => c.includes("offset=24"))).toBe(true);
  });

  it("writes filters to the URL and sends them to the API", async () => {
    const calls = stubApi({ "/products": page([PRODUCT]), "/facets": FACETS });
    renderAt("/");
    await screen.findByText("Boss (3)");
    fireEvent.change(screen.getByLabelText("Buscar"), { target: { value: " ds-1 " } });
    fireEvent.change(screen.getByLabelText("Marca"), { target: { value: "Boss" } });
    fireEvent.change(screen.getByLabelText("Precio máx."), { target: { value: "100" } });
    fireEvent.click(screen.getByText("Aplicar"));
    expect(location).toBe("/?q=ds-1&brand=Boss&max_price=100");
    await screen.findByText("Boss DS-1");
    expect(calls.at(-1)).toContain("q=ds-1&brand=Boss&max_price=100");
  });

  it("shows empty and unavailable states", async () => {
    stubApi({ "/products": page([]), "/facets": FACETS });
    renderAt("/?q=nada");
    expect(await screen.findByText("No hay productos con esos filtros.")).toBeTruthy();
    cleanup();
    stubApi({ "/products": 503, "/facets": 503 });
    renderAt("/");
    expect((await screen.findByRole("alert")).textContent).toContain("Servicio no disponible");
  });
});

const COMPARISON = {
  product: PRODUCT,
  currency: "USD",
  offers: [
    { offer_id: 1, store: STORE, current_price: "90.10", currency: "USD", in_stock: true,
      product_url: "https://a/1", diff_amount: "0.00", diff_pct: "0.0", is_best: true },
    { offer_id: 2, store: { id: 2, slug: "ditronics-ec", name: "Ditronics" }, current_price: "99.00",
      currency: "USD", in_stock: false, product_url: "https://b/2", diff_amount: "8.90",
      diff_pct: "9.9", is_best: false },
  ],
  other_currency_offers: [],
};
const HISTORY = {
  product_id: 7, currency: "USD",
  series: [{ offer_id: 1, store: STORE, points: [
    { observed_at: "2026-01-01T00:00:00Z", price: "100.00", currency: "USD", in_stock: true },
    { observed_at: "2026-01-05T00:00:00Z", price: "90.10", currency: "USD", in_stock: true },
  ] }],
};
const STATS = { product_id: 7, stats: [{ currency: "USD", min_price: "90.10", min_at: "2026-01-05T00:00:00Z",
  max_price: "100.00", max_at: "2026-01-01T00:00:00Z", first_price: "100.00", first_at: "2026-01-01T00:00:00Z",
  last_price: "90.10", last_at: "2026-01-05T00:00:00Z", points: 2 }] };

describe("ProductDetail", () => {
  it("shows the comparison, chart and stats", async () => {
    stubApi({ "/products/7/comparison": COMPARISON, "/products/7/history": HISTORY,
              "/products/7/price-stats": STATS });
    renderAt("/products/7");
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row");
    expect(rows[1].textContent).toContain("Mejor");
    expect(rows[2].textContent).toContain("+8.90 (9.9 %)");
    expect(rows[2].textContent).toContain("Agotado");
    const link = within(rows[1]).getByText("Ver en tienda");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    expect(await screen.findByRole("img", { name: /Historial de precios/ })).toBeTruthy();
    expect(screen.getByRole("img", { name: "Boss DS-1: sin imagen" })).toBeTruthy();
    expect(screen.getAllByTestId("series")).toHaveLength(1);
    expect(await screen.findByText("Mínimo histórico (USD)")).toBeTruthy();
  });

  it("shows not found for an unknown product", async () => {
    stubApi({});
    renderAt("/products/999");
    expect((await screen.findByRole("alert")).textContent).toBe("No encontrado.");
  });
});

describe("Deals", () => {
  it("lists deals or an empty message", async () => {
    stubApi({ "/deals": page([{ offer_id: 1, product_id: 7, product_name: "Boss DS-1", store: STORE,
      currency: "USD", current_price: "90.10", max_price: "100.00", max_at: "2026-01-01T00:00:00Z",
      discount_pct: "9.9" }]) });
    renderAt("/deals");
    expect(await screen.findByText("−9.9 %")).toBeTruthy();
    expect(screen.getByText("Boss DS-1").getAttribute("href")).toBe("/products/7");
    cleanup();
    stubApi({ "/deals": page([]) });
    renderAt("/deals");
    expect(await screen.findByText("Todavía no hay bajadas de precio registradas.")).toBeTruthy();
  });
});

describe("chart scale", () => {
  it("maps extremes to the plot edges and handles flat series", () => {
    const s = makeScale([0, 100], [10, 20], 100);
    expect(s.x(0)).toBe(64);
    expect(s.x(100)).toBe(624);
    expect(s.y(20)).toBe(16);
    expect(s.y(10)).toBe(212);
    const flat = makeScale([5], [7], 5);
    expect(Number.isFinite(flat.y(7)) && Number.isFinite(flat.x(5))).toBe(true);
  });

  it("draws a step path that holds the price until the end", () => {
    const s = makeScale([0, 50], [10, 20], 100);
    const d = stepPath([{ t: 0, p: 20 }, { t: 50, p: 10 }], s, 100);
    expect(d).toBe("M64.0,16.0 H344.0 V212.0 H624.0");
  });
});

describe("product images", () => {
  it("shows the store image and falls back to a placeholder on error", async () => {
    stubApi({ "/products": page([{ ...PRODUCT, image_url: "https://importmusic.ec/a-300.jpg" }]), "/facets": FACETS });
    renderAt("/");
    const img = (await screen.findByAltText("Boss DS-1")) as HTMLImageElement;
    expect(img.src).toBe("https://importmusic.ec/a-300.jpg");
    expect(img.getAttribute("referrerpolicy")).toBe("no-referrer");
    expect(img.getAttribute("loading")).toBe("lazy");
    fireEvent.error(img);
    // En la tarjeta la imagen es decorativa (el enlace con el nombre está al lado).
    expect(await screen.findByRole("img", { name: "Boss DS-1: sin imagen", hidden: true })).toBeTruthy();
  });
});

describe("category chips", () => {
  it("lists own categories and keeps other filters when switching", async () => {
    const facets = { brands: [{ name: "Boss", count: 3 }],
                     categories: [{ name: "guitarras", count: 9 }, { name: "accesorios", count: 2 }] };
    const calls = stubApi({ "/products": page([PRODUCT]), "/facets": facets });
    renderAt("/?brand=Boss&page=3");
    fireEvent.click(await screen.findByRole("button", { name: /Accesorios/ }));
    expect(location).toBe("/?brand=Boss&category=accesorios");
    await screen.findByText("Boss DS-1");
    expect(calls.at(-1)).toContain("category=accesorios");
    expect(screen.getByRole("button", { name: /Accesorios/ }).getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Todo" }));
    expect(location).toBe("/?brand=Boss");
  });

  it("keeps the category when applying the filter form", async () => {
    stubApi({ "/products": page([PRODUCT]), "/facets": FACETS });
    renderAt("/?category=pedales");
    await screen.findByText("Boss DS-1");
    fireEvent.change(screen.getByLabelText("Buscar"), { target: { value: "ds" } });
    fireEvent.click(screen.getByText("Aplicar"));
    expect(location).toBe("/?q=ds&category=pedales");
  });
});

describe("logo", () => {
  it("shows the brand logo linking home with an accessible name", async () => {
    stubApi({ "/products": page([]), "/facets": FACETS });
    renderAt("/deals");
    const home = screen.getByRole("link", { name: "RiffScout, inicio" });
    expect(home.getAttribute("href")).toBe("/");
    expect(home.querySelector("svg")).toBeTruthy();
  });
});

describe("account corner", () => {
  it("puts the login apart from the main navigation", async () => {
    stubApi({ "/products": page([]), "/facets": FACETS });
    renderAt("/deals");
    const nav = screen.getByRole("navigation", { name: "Principal" });
    const account = screen.getByRole("group", { name: "Cuenta" });
    expect(within(nav).queryByText("Entrar")).toBeNull();
    expect(within(account).getByText("Entrar").getAttribute("href")).toBe("/login");
  });
});

describe("accessory subcategories", () => {
  const facets = { brands: [], categories: [{ name: "accesorios", count: 5 }],
                   subcategories: [{ name: "cuerdas", count: 3 }, { name: "limpieza", count: 2 }] };

  it("only shows them inside accesorios and filters by subcategory", async () => {
    const calls = stubApi({ "/products": page([PRODUCT]), "/facets": facets });
    renderAt("/?category=accesorios");
    fireEvent.click(await screen.findByRole("button", { name: /Limpieza/ }));
    expect(location).toBe("/?category=accesorios&subcategory=limpieza");
    await screen.findByText("Boss DS-1");
    expect(calls.at(-1)).toContain("subcategory=limpieza");
    fireEvent.click(screen.getByRole("button", { name: /Todos los accesorios/ }));
    expect(location).toBe("/?category=accesorios");
  });

  it("hides them for other categories and clears them when switching", async () => {
    stubApi({ "/products": page([PRODUCT]), "/facets": facets });
    renderAt("/?category=accesorios&subcategory=cuerdas");
    fireEvent.click(await screen.findByRole("button", { name: "Todo" }));
    expect(location).toBe("/");
    expect(screen.queryByRole("navigation", { name: "Tipo de accesorio" })).toBeNull();
  });
});

describe("brand counts per category", () => {
  it("asks the facets for the selected category and keeps a selected brand", async () => {
    const calls = stubApi({ "/products": page([PRODUCT]),
      "/facets": { brands: [{ name: "Fender", count: 40 }], categories: [{ name: "guitarras", count: 50 }] } });
    renderAt("/?category=guitarras&brand=Boss");
    expect(await screen.findByText("Fender (40)")).toBeTruthy();
    expect(screen.getByText("Boss (0)")).toBeTruthy();
    expect(calls.some((c) => c === "/api/facets?category=guitarras")).toBe(true);
  });
});

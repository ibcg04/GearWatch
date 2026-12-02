import { type FormEvent, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type Facets, formatMoney, query } from "../api";
import ProductImage from "../components/ProductImage";
import { Empty, ErrorNotice, Loading } from "../components/Status";
import { useApi } from "../useApi";

export const PAGE_SIZE = 24;
// v1.5: subcategorías de accesorios.
export const SUBCATEGORY_LABELS: Record<string, string> = {
  cables: "Cables",
  correas: "Correas",
  forros: "Forros y estuches",
  soportes: "Soportes",
  cuerdas: "Cuerdas",
  puas: "Púas",
  afinadores: "Afinadores",
  capos: "Capos",
  limpieza: "Limpieza",
  interfaces: "Interfaces",
  ecualizadores: "Ecualizadores",
  energia: "Fuentes de poder",
  inalambricos: "Inalámbricos",
  repuestos: "Repuestos",
  otros: "Otros",
};
export const CATEGORY_LABELS: Record<string, string> = {
  guitarras: "Guitarras",
  bajos: "Bajos",
  amplificadores: "Amplificadores",
  pedales: "Pedales",
  pedaleras: "Pedaleras",
  accesorios: "Accesorios",
};
const FILTERS = ["q", "brand", "category", "subcategory", "min_price", "max_price", "in_stock", "sort"] as const;
const SORTS: [string, string][] = [
  ["", "Relevancia"],
  ["price", "Precio: menor a mayor"],
  ["-price", "Precio: mayor a menor"],
  ["name", "Nombre A–Z"],
  ["newest", "Más recientes"],
];

export default function Catalog() {
  // D4: todo el estado de búsqueda vive en la URL.
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get("page")) || 1);
  const filters = Object.fromEntries(FILTERS.map((k) => [k, params.get(k) ?? ""]));
  const qs = query({ ...filters, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE });

  const products = useApi((s) => api.products(qs, s), [qs]);
  const facetsQs = query({ category: filters.category, subcategory: filters.subcategory });
  const facets = useApi((s) => api.facets(facetsQs, s), [facetsQs]);
  // Mientras llegan las facetas de la nueva categoría se muestran las anteriores (sin parpadeo).
  const lastFacets = useRef<Facets | null>(null);
  if (facets.status === "ok") lastFacets.current = facets.data;
  const shown = lastFacets.current;

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const next = new URLSearchParams();
    for (const k of FILTERS) {
      const v = String(data.get(k) ?? "").trim();
      if (v) next.set(k, v);
    }
    setParams(next);
  }

  /** v1.2: cambiar de categoría conserva los demás filtros y vuelve a la página 1. */
  function setCategory(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set("category", value);
    else next.delete("category");
    next.delete("subcategory");
    next.delete("page");
    setParams(next);
  }

  function setSubcategory(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set("subcategory", value);
    else next.delete("subcategory");
    next.delete("page");
    setParams(next);
  }

  function goTo(p: number) {
    const next = new URLSearchParams(params);
    if (p > 1) next.set("page", String(p));
    else next.delete("page");
    setParams(next);
  }

  const scopedBrands = shown?.brands ?? [];
  // La marca elegida se conserva aunque no tenga productos en esta categoría.
  const brands =
    filters.brand && !scopedBrands.some((b) => b.name.toLowerCase() === filters.brand.toLowerCase())
      ? [...scopedBrands, { name: filters.brand, count: 0 }]
      : scopedBrands;
  const categories = shown?.categories ?? [];
  const subcategories = shown?.subcategories ?? [];

  return (
    <section>
      <h1>Catálogo</h1>
      <nav className="chips" aria-label="Categorías">
        <button
          type="button"
          className={filters.category ? "chip" : "chip active"}
          aria-pressed={!filters.category}
          onClick={() => setCategory("")}
        >
          Todo
        </button>
        {categories.map((c) => (
          <button
            key={c.name}
            type="button"
            className={filters.category === c.name ? "chip active" : "chip"}
            aria-pressed={filters.category === c.name}
            onClick={() => setCategory(c.name)}
          >
            {CATEGORY_LABELS[c.name] ?? c.name} <span className="chip-count">{c.count}</span>
          </button>
        ))}
      </nav>
      {filters.category === "accesorios" && subcategories.length > 0 && (
        <nav className="chips sub" aria-label="Tipo de accesorio">
          <button
            type="button"
            className={filters.subcategory ? "chip" : "chip active"}
            aria-pressed={!filters.subcategory}
            onClick={() => setSubcategory("")}
          >
            Todos los accesorios
          </button>
          {subcategories.map((c) => (
            <button
              key={c.name}
              type="button"
              className={filters.subcategory === c.name ? "chip active" : "chip"}
              aria-pressed={filters.subcategory === c.name}
              onClick={() => setSubcategory(c.name)}
            >
              {SUBCATEGORY_LABELS[c.name] ?? c.name} <span className="chip-count">{c.count}</span>
            </button>
          ))}
        </nav>
      )}
      <form className="filters" onSubmit={onSubmit} key={params.toString()} role="search">
        <label>
          Buscar
          <input name="q" type="search" defaultValue={filters.q} maxLength={100} />
        </label>
        <label>
          Marca
          <select name="brand" defaultValue={filters.brand}>
            <option value="">Todas</option>
            {brands.map((b) => (
              <option key={b.name} value={b.name}>
                {b.name} ({b.count})
              </option>
            ))}
          </select>
        </label>
        <input type="hidden" name="category" value={filters.category} />
        <input type="hidden" name="subcategory" value={filters.subcategory} />
        <label>
          Precio mín.
          <input name="min_price" type="number" min="0" step="0.01" defaultValue={filters.min_price} />
        </label>
        <label>
          Precio máx.
          <input name="max_price" type="number" min="0" step="0.01" defaultValue={filters.max_price} />
        </label>
        <label>
          Disponibilidad
          <select name="in_stock" defaultValue={filters.in_stock}>
            <option value="">Cualquiera</option>
            <option value="true">En stock</option>
            <option value="false">Agotado</option>
          </select>
        </label>
        <label>
          Orden
          <select name="sort" defaultValue={filters.sort}>
            {SORTS.map(([v, t]) => (
              <option key={v} value={v}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <div className="actions">
          <button type="submit">Aplicar</button>
          <button type="button" className="ghost" onClick={() => setParams(new URLSearchParams())}>
            Limpiar
          </button>
        </div>
      </form>

      {products.status === "loading" && <Loading />}
      {products.status === "error" && <ErrorNotice error={products.error} />}
      {products.status === "ok" &&
        (products.data.items.length === 0 ? (
          <Empty>No hay productos con esos filtros.</Empty>
        ) : (
          <>
            <p className="count">{products.data.total} productos</p>
            <ul className="grid">
              {products.data.items.map((p) => (
                <li key={p.id} className="card">
                  <Link to={`/products/${p.id}`} tabIndex={-1} aria-hidden="true">
                    <ProductImage src={p.image_url} alt={p.name} />
                  </Link>
                  <Link to={`/products/${p.id}`}>
                    <span className="name">{p.name}</span>
                  </Link>
                  {p.brand && <span className="muted">{p.brand}</span>}
                  {p.best_offer ? (
                    <span className="price">
                      {formatMoney(p.best_offer.current_price, p.best_offer.currency)}
                      {!p.best_offer.in_stock && <span className="tag">Agotado</span>}
                    </span>
                  ) : (
                    <span className="muted">Sin ofertas</span>
                  )}
                  <span className="muted small">
                    {p.stores_count} {p.stores_count === 1 ? "tienda" : "tiendas"}
                  </span>
                </li>
              ))}
            </ul>
            <Pager page={page} total={products.data.total} onChange={goTo} />
          </>
        ))}
    </section>
  );
}

function Pager({ page, total, onChange }: { page: number; total: number; onChange: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  if (pages === 1) return null;
  return (
    <nav className="pager" aria-label="Paginación">
      <button disabled={page <= 1} onClick={() => onChange(page - 1)}>
        Anterior
      </button>
      <span>
        Página {page} de {pages}
      </span>
      <button disabled={page >= pages} onClick={() => onChange(page + 1)}>
        Siguiente
      </button>
    </nav>
  );
}

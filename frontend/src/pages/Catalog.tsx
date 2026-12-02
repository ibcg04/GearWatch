import { type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, formatMoney, query } from "../api";
import ProductImage from "../components/ProductImage";
import { Empty, ErrorNotice, Loading } from "../components/Status";
import { useApi } from "../useApi";

export const PAGE_SIZE = 24;
const FILTERS = ["q", "brand", "category", "min_price", "max_price", "in_stock", "sort"] as const;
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
  const facets = useApi((s) => api.facets(s), []);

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

  function goTo(p: number) {
    const next = new URLSearchParams(params);
    if (p > 1) next.set("page", String(p));
    else next.delete("page");
    setParams(next);
  }

  const brands = facets.status === "ok" ? facets.data.brands : [];
  const categories = facets.status === "ok" ? facets.data.categories : [];

  return (
    <section>
      <h1>Catálogo</h1>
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
        <label>
          Categoría
          <select name="category" defaultValue={filters.category}>
            <option value="">Todas</option>
            {categories.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name} ({c.count})
              </option>
            ))}
          </select>
        </label>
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

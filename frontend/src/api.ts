// D3: cliente tipado a mano con los esquemas de la API. Los precios son cadenas.

export type Money = string;

export interface StoreRef {
  id: number;
  slug: string;
  name: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface BestOffer {
  current_price: Money;
  currency: string;
  in_stock: boolean;
  store_slug: string;
}

export interface Product {
  id: number;
  name: string;
  brand: string | null;
  model: string | null;
  category: string | null;
  description: string | null;
  image_url: string | null;
  created_at: string;
  best_offer: BestOffer | null;
  offers_count: number;
  stores_count: number;
}

export interface Offer {
  id: number;
  product_id: number;
  store: StoreRef;
  current_price: Money;
  currency: string;
  product_url: string;
  in_stock: boolean;
}

export interface ComparisonOffer {
  offer_id: number;
  store: StoreRef;
  current_price: Money;
  currency: string;
  in_stock: boolean;
  product_url: string;
  diff_amount: string;
  diff_pct: string;
  is_best: boolean;
}

export interface Comparison {
  product: Product;
  currency: string | null;
  offers: ComparisonOffer[];
  other_currency_offers: Offer[];
}

export interface HistoryPoint {
  observed_at: string;
  price: Money;
  currency: string;
  in_stock: boolean;
}

export interface ProductHistory {
  product_id: number;
  currency: string | null;
  series: { offer_id: number; store: StoreRef; points: HistoryPoint[] }[];
}

export interface PriceStats {
  currency: string;
  min_price: Money;
  min_at: string;
  max_price: Money;
  max_at: string;
  first_price: Money;
  first_at: string;
  last_price: Money;
  last_at: string;
  points: number;
}

export interface Facet {
  name: string;
  count: number;
}

export interface Facets {
  brands: Facet[];
  categories: Facet[];
}

export interface Deal {
  offer_id: number;
  product_id: number;
  product_name: string;
  store: StoreRef;
  currency: string;
  current_price: Money;
  max_price: Money;
  max_at: string;
  discount_pct: string;
}

export class ApiError extends Error {
  constructor(
    public readonly kind: "not_found" | "unavailable" | "bad_request",
    message: string,
  ) {
    super(message);
  }
}

export const BASE = "/api";

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { signal, headers: { Accept: "application/json" } });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError("unavailable", "Servicio no disponible");
  }
  if (res.status === 404) throw new ApiError("not_found", "No encontrado");
  if (res.status === 422) throw new ApiError("bad_request", "Parámetros no válidos");
  if (!res.ok) throw new ApiError("unavailable", "Servicio no disponible");
  return (await res.json()) as T;
}

/** Construye la query omitiendo valores vacíos. */
export function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== "") q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const api = {
  products: (qs: string, signal?: AbortSignal) => getJson<Page<Product>>(`/products${qs}`, signal),
  comparison: (id: number, signal?: AbortSignal) =>
    getJson<Comparison>(`/products/${id}/comparison`, signal),
  history: (id: number, signal?: AbortSignal) =>
    getJson<ProductHistory>(`/products/${id}/history`, signal),
  stats: (id: number, signal?: AbortSignal) =>
    getJson<{ product_id: number; stats: PriceStats[] }>(`/products/${id}/price-stats`, signal),
  facets: (signal?: AbortSignal) => getJson<Facets>("/facets", signal),
  deals: (qs: string, signal?: AbortSignal) => getJson<Page<Deal>>(`/deals${qs}`, signal),
};

/** D3: el precio se muestra tal cual llega, con su moneda. */
export function formatMoney(amount: Money, currency: string): string {
  return currency === "USD" ? `$${amount}` : `${amount} ${currency}`;
}

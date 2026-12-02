import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { AuthError, account, formatMoney, session, type Watch } from "../api";
import ProductImage from "../components/ProductImage";

export default function Watches() {
  const [items, setItems] = useState<Watch[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!session.get()) return;
    account.watches().then(
      (page) => setItems(page!.items),
      (err) => setError(err instanceof AuthError ? err.message : "Error inesperado"),
    );
  }, []);

  if (!session.get()) return <Navigate to="/login" replace />;

  async function remove(productId: number) {
    await account.deleteWatch(productId);
    setItems((prev) => prev?.filter((w) => w.product_id !== productId) ?? null);
  }

  return (
    <section>
      <h1>Mis favoritos</h1>
      {error && <p className="notice error" role="alert">{error}</p>}
      {items === null && !error && <p className="notice" role="status">Cargando…</p>}
      {items?.length === 0 && <p className="notice">Aún no sigues ningún producto.</p>}
      {items && items.length > 0 && (
        <ul className="deals">
          {items.map((w) => (
            <li key={w.product_id}>
              <ProductImage src={w.image_url} alt={w.product_name} size="thumb" />
              <Link to={`/products/${w.product_id}`}>{w.product_name}</Link>
              <span className="muted">
                {w.target_price && w.currency
                  ? `Objetivo ${formatMoney(w.target_price, w.currency)}`
                  : "Sin objetivo"}
              </span>
              <span className="price">
                {w.best_offer ? formatMoney(w.best_offer.current_price, w.best_offer.currency) : "—"}
              </span>
              <button className="ghost" onClick={() => remove(w.product_id)}>
                Dejar de seguir
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

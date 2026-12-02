import { Link, useParams } from "react-router-dom";
import { api, formatMoney } from "../api";
import FollowForm from "../components/FollowForm";
import PriceChart from "../components/PriceChart";
import ProductImage from "../components/ProductImage";
import { ErrorNotice, Loading } from "../components/Status";
import { useApi } from "../useApi";

const fmtDate = (iso: string) => new Date(iso).toLocaleDateString("es-EC");

export default function ProductDetail() {
  const id = Number(useParams().id);
  const valid = Number.isInteger(id) && id > 0;
  const comparison = useApi((s) => (valid ? api.comparison(id, s) : Promise.reject()), [id]);
  const history = useApi((s) => (valid ? api.history(id, s) : Promise.reject()), [id]);
  const stats = useApi((s) => (valid ? api.stats(id, s) : Promise.reject()), [id]);

  if (!valid) return <p className="notice error">Producto no válido.</p>;
  if (comparison.status === "loading") return <Loading />;
  if (comparison.status === "error") return <ErrorNotice error={comparison.error} />;

  const { product, offers, other_currency_offers: others, currency } = comparison.data;
  return (
    <article>
      <p>
        <Link to="/">← Volver al catálogo</Link>
      </p>
      <div className="product-head">
        <ProductImage src={product.image_url} alt={product.name} size="large" />
        <div>
          <h1>{product.name}</h1>
          <p className="muted">
            {[product.brand, product.model].filter(Boolean).join(" · ") || "Marca no identificada"}
          </p>
        </div>
      </div>

      <FollowForm productId={product.id} currency={currency} />

      <h2>Comparador de tiendas</h2>
      {offers.length === 0 ? (
        <p className="notice">Este producto no tiene ofertas.</p>
      ) : (
        <table className="compare">
          <caption className="muted small">Precios en {currency}; diferencia contra la mejor oferta.</caption>
          <thead>
            <tr>
              <th scope="col">Tienda</th>
              <th scope="col">Precio</th>
              <th scope="col">Diferencia</th>
              <th scope="col">Stock</th>
              <th scope="col">Enlace</th>
            </tr>
          </thead>
          <tbody>
            {offers.map((o) => (
              <tr key={o.offer_id} className={o.is_best ? "best" : undefined}>
                <th scope="row">
                  {o.store.name}
                  {o.is_best && <span className="tag good">Mejor</span>}
                </th>
                <td>{formatMoney(o.current_price, o.currency)}</td>
                <td>{o.is_best ? "—" : `+${o.diff_amount} (${o.diff_pct} %)`.replace("+-", "-")}</td>
                <td>{o.in_stock ? "En stock" : "Agotado"}</td>
                <td>
                  <a href={o.product_url} target="_blank" rel="noopener noreferrer">
                    Ver en tienda
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {(comparison.data.unlisted_offers ?? []).length > 0 && (
        <p className="muted small">
          Ya no publicadas:{" "}
          {comparison.data.unlisted_offers!
            .map((o) => `${o.store.name} (último precio ${formatMoney(o.current_price, o.currency)})`)
            .join(", ")}
        </p>
      )}
      {others.length > 0 && (
        <p className="muted small">
          Otras monedas: {others.map((o) => `${o.store.name} ${formatMoney(o.current_price, o.currency)}`).join(", ")}
        </p>
      )}

      <h2>Historial de precios</h2>
      {history.status === "loading" && <Loading />}
      {history.status === "error" && <ErrorNotice error={history.error} />}
      {history.status === "ok" && <PriceChart history={history.data} />}

      {stats.status === "ok" && stats.data.stats.length > 0 && (
        <dl className="stats">
          {stats.data.stats.map((s) => (
            <div key={s.currency}>
              <dt>Mínimo histórico ({s.currency})</dt>
              <dd>
                {formatMoney(s.min_price, s.currency)} <span className="muted small">{fmtDate(s.min_at)}</span>
              </dd>
              <dt>Máximo histórico ({s.currency})</dt>
              <dd>
                {formatMoney(s.max_price, s.currency)} <span className="muted small">{fmtDate(s.max_at)}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}
    </article>
  );
}

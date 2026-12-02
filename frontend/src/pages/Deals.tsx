import { Link } from "react-router-dom";
import { api, formatMoney, query } from "../api";
import ProductImage from "../components/ProductImage";
import { Empty, ErrorNotice, Loading } from "../components/Status";
import { useApi } from "../useApi";

export default function Deals() {
  const deals = useApi((s) => api.deals(query({ limit: 50 }), s), []);
  return (
    <section>
      <h1>Mayores descuentos</h1>
      <p className="muted">Precio actual frente al máximo que registramos para esa oferta.</p>
      {deals.status === "loading" && <Loading />}
      {deals.status === "error" && <ErrorNotice error={deals.error} />}
      {deals.status === "ok" &&
        (deals.data.items.length === 0 ? (
          <Empty>Todavía no hay bajadas de precio registradas.</Empty>
        ) : (
          <ol className="deals">
            {deals.data.items.map((d) => (
              <li key={d.offer_id}>
                <ProductImage src={d.image_url} alt={d.product_name} size="thumb" />
                <span className="tag good">−{d.discount_pct} %</span>
                <Link to={`/products/${d.product_id}`}>{d.product_name}</Link>
                <span className="muted">{d.store.name}</span>
                <span className="price">
                  {formatMoney(d.current_price, d.currency)}{" "}
                  <s className="muted">{formatMoney(d.max_price, d.currency)}</s>
                </span>
              </li>
            ))}
          </ol>
        ))}
    </section>
  );
}

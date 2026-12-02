import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { AuthError, account, session } from "../api";

/** D12: seguir un producto con precio objetivo opcional en la moneda base. */
export default function FollowForm({ productId, currency }: { productId: number; currency: string | null }) {
  const [message, setMessage] = useState("");

  if (!session.get()) {
    return (
      <p className="muted">
        <Link to="/login">Inicia sesión</Link> para seguir este producto y recibir alertas.
      </p>
    );
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const target = String(new FormData(e.currentTarget).get("target") ?? "").trim();
    try {
      await account.putWatch(productId, target || null, target ? currency : null);
      setMessage(target ? `Te avisaremos si baja a ${target} ${currency} o menos.` : "Producto seguido.");
    } catch (err) {
      setMessage(err instanceof AuthError ? err.message : "Error inesperado");
    }
  }

  return (
    <form className="follow" onSubmit={onSubmit}>
      <label>
        Precio objetivo ({currency ?? "—"})
        <input name="target" type="number" min="0.01" step="0.01" disabled={!currency} />
      </label>
      <button type="submit">Seguir</button>
      {message && <span role="status">{message}</span>}
    </form>
  );
}

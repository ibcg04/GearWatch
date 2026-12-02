import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AuthError, account } from "../api";

/** v1.0 D5: consume el token del enlace del correo una sola vez. */
export default function Verify() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [status, setStatus] = useState<"working" | "ok" | "error">(token ? "working" : "error");
  const [message, setMessage] = useState(token ? "" : "Falta el token de verificación.");
  const sent = useRef(false);

  useEffect(() => {
    if (!token || sent.current) return; // StrictMode monta dos veces: un solo intento
    sent.current = true;
    account.verify(token).then(
      () => setStatus("ok"),
      (err) => {
        setStatus("error");
        setMessage(err instanceof AuthError ? err.message : "Error inesperado");
      },
    );
  }, [token]);

  return (
    <section className="narrow">
      <h1>Verificación de correo</h1>
      {status === "working" && <p className="notice" role="status">Verificando…</p>}
      {status === "ok" && (
        <p className="notice" role="status">
          Correo verificado. Ya recibirás alertas de precio. <Link to="/watches">Ver mis favoritos</Link>
        </p>
      )}
      {status === "error" && (
        <p className="notice error" role="alert">
          {message}
        </p>
      )}
    </section>
  );
}

import type { ApiError } from "../api";

export function Loading() {
  return (
    <p className="notice" role="status">
      Cargando…
    </p>
  );
}

export function ErrorNotice({ error }: { error: ApiError }) {
  const text =
    error.kind === "not_found"
      ? "No encontrado."
      : error.kind === "bad_request"
        ? "Los filtros no son válidos."
        : "Servicio no disponible. Intenta de nuevo en unos minutos.";
  return (
    <p className="notice error" role="alert">
      {text}
    </p>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="notice">{children}</p>;
}

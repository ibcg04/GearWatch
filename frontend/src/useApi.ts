import { useEffect, useState } from "react";
import { ApiError } from "./api";

export type State<T> =
  | { status: "loading" }
  | { status: "error"; error: ApiError }
  | { status: "ok"; data: T };

/** Carga con cancelación al cambiar las dependencias. */
export function useApi<T>(load: (signal: AbortSignal) => Promise<T>, deps: unknown[]): State<T> {
  const [state, setState] = useState<State<T>>({ status: "loading" });
  useEffect(() => {
    const ctrl = new AbortController();
    setState({ status: "loading" });
    load(ctrl.signal).then(
      (data) => setState({ status: "ok", data }),
      (err: unknown) => {
        if (ctrl.signal.aborted) return;
        setState({
          status: "error",
          error: err instanceof ApiError ? err : new ApiError("unavailable", "Servicio no disponible"),
        });
      },
    );
    return () => ctrl.abort();
  }, deps);
  return state;
}

import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AuthError, account } from "../api";

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const email = String(data.get("email"));
    const password = String(data.get("password"));
    setBusy(true);
    setError("");
    try {
      if (mode === "register") await account.register(email, password);
      await account.login(email, password);
      onLogin();
      navigate("/watches");
    } catch (err) {
      setError(err instanceof AuthError ? err.message : "Error inesperado");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="narrow">
      <h1>{mode === "login" ? "Iniciar sesión" : "Crear cuenta"}</h1>
      <form className="stack" onSubmit={onSubmit}>
        <label>
          Correo
          <input name="email" type="email" required autoComplete="email" />
        </label>
        <label>
          Contraseña
          <input
            name="password"
            type="password"
            required
            minLength={mode === "register" ? 10 : 1}
            maxLength={128}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
          />
        </label>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy}>
          {mode === "login" ? "Entrar" : "Registrarme"}
        </button>
      </form>
      <button className="ghost" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "¿No tienes cuenta? Regístrate" : "Ya tengo cuenta"}
      </button>
    </section>
  );
}

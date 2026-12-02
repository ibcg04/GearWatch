import { useEffect, useState } from "react";
import { AuthError, account } from "../api";

/** v1.0 D5: aviso mientras el correo no esté verificado. */
export default function VerifyBanner() {
  const [unverified, setUnverified] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    account.me().then((me) => setUnverified(!me!.email_verified), () => undefined);
  }, []);

  if (!unverified) return null;

  async function resend() {
    try {
      await account.resendVerification();
      setMessage("Te enviamos un nuevo enlace.");
    } catch (err) {
      setMessage(err instanceof AuthError ? err.message : "Error inesperado");
    }
  }

  return (
    <div className="notice banner" role="status">
      Confirma tu correo para recibir alertas de precio.{" "}
      <button className="ghost" onClick={resend}>
        Reenviar enlace
      </button>{" "}
      {message}
    </div>
  );
}

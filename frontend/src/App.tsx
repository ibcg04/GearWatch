import { useState } from "react";
import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { account, session } from "./api";
import Logo from "./components/Logo";
import Catalog from "./pages/Catalog";
import Deals from "./pages/Deals";
import Login from "./pages/Login";
import Verify from "./pages/Verify";
import VerifyBanner from "./components/VerifyBanner";
import ProductDetail from "./pages/ProductDetail";
import Watches from "./pages/Watches";

export default function App() {
  const [loggedIn, setLoggedIn] = useState(() => Boolean(session.get()));
  const navigate = useNavigate();
  async function logout() {
    await account.logout().catch(() => undefined);
    setLoggedIn(false);
    navigate("/");
  }
  return (
    <>
      <header className="topbar">
        <NavLink to="/" className="brand" aria-label="RiffScout, inicio">
          <Logo />
        </NavLink>
        <nav aria-label="Principal">
          <NavLink to="/" end>
            Catálogo
          </NavLink>
          <NavLink to="/deals">Descuentos</NavLink>
        </nav>
        {/* v1.4: la cuenta va aparte, en la esquina superior derecha. */}
        <div className="account" aria-label="Cuenta" role="group">
          {loggedIn ? (
            <>
              <NavLink to="/watches" className="account-link">
                Mis favoritos
              </NavLink>
              <button className="account-btn ghost-light" onClick={logout}>
                Salir
              </button>
            </>
          ) : (
            <NavLink to="/login" className="account-btn">
              Entrar
            </NavLink>
          )}
        </div>
      </header>
      <main>
        {loggedIn && <VerifyBanner />}
        <Routes>
          <Route path="/" element={<Catalog />} />
          <Route path="/products/:id" element={<ProductDetail />} />
          <Route path="/deals" element={<Deals />} />
          <Route path="/login" element={<Login onLogin={() => setLoggedIn(true)} />} />
          <Route path="/watches" element={<Watches />} />
          <Route path="/verify" element={<Verify />} />
          <Route path="*" element={<p className="notice">Página no encontrada.</p>} />
        </Routes>
      </main>
    </>
  );
}

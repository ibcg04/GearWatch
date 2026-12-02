import { NavLink, Route, Routes } from "react-router-dom";
import Catalog from "./pages/Catalog";
import Deals from "./pages/Deals";
import ProductDetail from "./pages/ProductDetail";

export default function App() {
  return (
    <>
      <header className="topbar">
        <NavLink to="/" className="brand">
          GearWatch
        </NavLink>
        <nav aria-label="Principal">
          <NavLink to="/" end>
            Catálogo
          </NavLink>
          <NavLink to="/deals">Descuentos</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Catalog />} />
          <Route path="/products/:id" element={<ProductDetail />} />
          <Route path="/deals" element={<Deals />} />
          <Route path="*" element={<p className="notice">Página no encontrada.</p>} />
        </Routes>
      </main>
    </>
  );
}

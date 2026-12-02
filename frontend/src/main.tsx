import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
// v1.4: fuentes incluidas en el sitio (la CSP solo permite el propio origen).
import "@fontsource-variable/fraunces";
import "@fontsource-variable/manrope";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);

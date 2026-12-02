/** v1.4: logo de GearWatch. Púa de guitarra (el equipo) con la esfera de un reloj
 * (vigilar precios) y una flecha hacia abajo (el precio que baja). Misma forma que
 * `public/favicon.svg`. */
export function LogoMark({ size = 32, onDark = false }: { size?: number; onDark?: boolean }) {
  const pick = "M32 61C21 51 5 33 5 20.5 5 9 17.5 3 32 3s27 6 27 17.5C59 33 43 51 32 61Z";
  // Sobre la barra vino se invierte: púa crema y reloj vino, para que no se pierda.
  const body = onDark ? "#f8efe3" : "#6b1e3a";
  const dial = onDark ? "#6b1e3a" : "#f3dcae";
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <path d={pick} fill={body} />
      <path d={pick} fill="none" stroke="#b5832f" strokeWidth="2.5" />
      <circle cx="32" cy="23" r="13" fill="none" stroke={dial} strokeWidth="3" />
      <path d="M32 23V14M32 23l7 5" fill="none" stroke={dial} strokeWidth="3" strokeLinecap="round" />
      <circle cx="32" cy="23" r="2.6" fill="#b5832f" />
      <path d="M26 44l6 5 6-5" fill="none" stroke="#b5832f" strokeWidth="2.6"
            strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Ícono + nombre. «Gear» en crema y «Watch» en latón sobre la barra vino. */
export default function Logo() {
  return (
    <span className="logo">
      <LogoMark size={34} onDark />
      <span className="logo-word">
        Gear<span className="logo-accent">Watch</span>
      </span>
    </span>
  );
}

/** v1.4: logo de RiffScout. Una lupa de explorador cuyo mango es el mástil de una
 * guitarra (con trastes y clavijero) y cuyo lente guarda una púa. Misma forma que
 * `public/favicon.svg`. */
export function LogoMark({ size = 32, onDark = false }: { size?: number; onDark?: boolean }) {
  // Sobre la barra vino se invierte el lente: crema con la púa en vino.
  const lens = onDark ? "#f8efe3" : "#6b1e3a";
  const pick = onDark ? "#6b1e3a" : "#f3dcae";
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <g transform="translate(25 25) rotate(-45)">
        <rect x="-3.8" y="17" width="7.6" height="16" rx="1" fill="#b5832f" />
        <path d="M-3.8 22h7.6M-3.8 27h7.6" stroke="#6b1e3a" strokeWidth="1.7" />
        <rect x="-6.5" y="32" width="13" height="11" rx="3.2" fill="#6b1e3a" stroke="#b5832f"
              strokeWidth="2.2" />
        <circle cx="-8.2" cy="35.5" r="2" fill="#b5832f" />
        <circle cx="8.2" cy="35.5" r="2" fill="#b5832f" />
        <circle cx="-8.2" cy="40" r="2" fill="#b5832f" />
        <circle cx="8.2" cy="40" r="2" fill="#b5832f" />
      </g>
      <circle cx="25" cy="25" r="19" fill={lens} stroke="#b5832f" strokeWidth="4.5" />
      <path d="M25 38c-4.6-4.2-10-10.8-10-15.5 0-4.6 4.5-7 10-7s10 2.4 10 7c0 4.7-5.4 11.3-10 15.5Z"
            fill={pick} />
    </svg>
  );
}

export const BRAND = "RiffScout";
export const TAGLINE = "Explorador de instrumentos y ofertas";

/** Ícono + nombre + lema. «Riff» en crema y «Scout» en latón sobre la barra vino. */
export default function Logo() {
  return (
    <span className="logo">
      <LogoMark size={40} onDark />
      <span className="logo-text">
        <span className="logo-word">
          Riff<span className="logo-accent">Scout</span>
        </span>
        <span className="logo-tagline">{TAGLINE}</span>
      </span>
    </span>
  );
}

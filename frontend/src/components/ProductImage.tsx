import { useState } from "react";

/** v1.1: imagen del producto con marcador si falta o no carga. */
export default function ProductImage({
  src,
  alt,
  size = "card",
}: {
  src: string | null | undefined;
  alt: string;
  size?: "card" | "large" | "thumb";
}) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    return (
      <div className={`product-img placeholder ${size}`} role="img" aria-label={`${alt}: sin imagen`}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 5h16v14H4z M4 15l4-4 4 4 3-3 5 5" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <circle cx="15.5" cy="9" r="1.5" fill="currentColor" />
        </svg>
      </div>
    );
  }
  return (
    <img
      className={`product-img ${size}`}
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
    />
  );
}

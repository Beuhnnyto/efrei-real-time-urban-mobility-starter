/** Marque Voltaire : un éclair qui est aussi une ligne à deux stations. */
export function BrandMark({ size = 30 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="brand-mark">
      <rect width="32" height="32" rx="8" fill="var(--ink)" />
      <path d="M18 5 9 17.5h6L13 27l10-13h-6.2z" fill="var(--line)" />
      <circle cx="9" cy="17.5" r="2.4" fill="var(--card)" stroke="var(--line)" strokeWidth="1.6" />
      <circle cx="23" cy="14" r="2.4" fill="var(--card)" stroke="var(--line)" strokeWidth="1.6" />
    </svg>
  );
}

export default function Brand() {
  return (
    <a className="brand" href="#top" aria-label="Voltaire, retour en haut">
      <BrandMark />
      <span className="brand-text">
        <strong>Voltaire</strong>
        <small>Flotte Dott · Paris</small>
      </span>
    </a>
  );
}

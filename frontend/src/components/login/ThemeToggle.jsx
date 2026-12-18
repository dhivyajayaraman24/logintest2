export default function ThemeToggle({ dark, onToggle }) {
  return (
    <button
      className="login-theme"
      type="button"
      role="switch"
      aria-label="Dark mode"
      aria-checked={dark}
      onClick={onToggle}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        {dark ? (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19" />
          </>
        ) : (
          <path d="M20.5 15.1A9 9 0 0 1 8.9 3.5a9 9 0 1 0 11.6 11.6Z" />
        )}
      </svg>
    </button>
  );
}

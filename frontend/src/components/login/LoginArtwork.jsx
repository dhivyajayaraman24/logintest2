export default function LoginArtwork() {
  return (
    <div className="login-artwork">
      <svg className="login-arches" viewBox="0 0 560 520" aria-hidden="true" focusable="false">
        <path d="M44 520V280a236 236 0 0 1 472 0v240" />
        <path d="M81 520V280a199 199 0 0 1 398 0v240" />
        <path d="M118 520V280a162 162 0 0 1 324 0v240" />
        <path d="M155 520V280a125 125 0 0 1 250 0v240" />
      </svg>
      <div className="login-art-caption">
        <svg className="login-art-shield" viewBox="0 0 120 132" aria-hidden="true" focusable="false">
          <path d="M60 5 11 24v32c0 31 18 54 49 70 31-16 49-39 49-70V24Z" />
          <path d="M60 15 21 31v25c0 25 14 44 39 59 25-15 39-34 39-59V31Z" />
          <rect x="44" y="56" width="32" height="25" rx="4" />
          <path d="M51 56v-7a9 9 0 0 1 18 0v7m-9 10v6" />
        </svg>
        <p className="login-eyebrow">Employee access</p>
        <p className="login-art-title">Your company account</p>
      </div>
    </div>
  );
}

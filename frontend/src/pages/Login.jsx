import { useEffect, useId, useRef } from 'react';

import LoginShell from '../components/login/LoginShell.jsx';

export default function Login({ showRetry }) {
  const heading = useRef(null);
  const retryId = useId();

  useEffect(() => {
    if (showRetry) {
      heading.current?.focus();
    }
  }, [showRetry]);

  return (
    <LoginShell>
      <span className="login-lock">
        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <rect x="5" y="10" width="14" height="11" rx="2" />
          <path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v3" />
        </svg>
      </span>
      <p className="login-eyebrow">Company account</p>
      <h1
        ref={heading}
        tabIndex={showRetry ? -1 : undefined}
        aria-describedby={showRetry ? retryId : undefined}
      >
        Employee sign-in
      </h1>
      <p className="login-description">
        Use your existing company account to access the application.
      </p>
      {showRetry && (
        <div id={retryId} className="login-retry">
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7v6m0 4h.01" />
          </svg>
          <p>Sign-in did not complete. Select Sign in to try again.</p>
        </div>
      )}
      <a className="login-action" href="/api/auth/login">
        Sign in
        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <path d="M4 12h15m-6-6 6 6-6 6" />
        </svg>
      </a>
      <p className="login-helper">You’ll continue to your company’s hosted sign-in page.</p>
    </LoginShell>
  );
}

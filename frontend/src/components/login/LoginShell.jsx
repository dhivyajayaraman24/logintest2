import { useState } from 'react';

import LoginArtwork from './LoginArtwork.jsx';
import ThemeToggle from './ThemeToggle.jsx';

const brandName = 'Company application';

export default function LoginShell({ children }) {
  const [dark, setDark] = useState(false);

  return (
    <div className="login-page" data-theme={dark ? 'dark' : 'light'}>
      <a className="login-skip" href="#main-content">Skip to main content</a>
      <header className="login-header">
        <div className="login-wrap login-header-inner">
          <p className="login-brand">
            <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <path d="M12 2 4 5v6c0 5 3.4 8.6 8 11 4.6-2.4 8-6 8-11V5l-8-3Z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
            {brandName}
          </p>
          <ThemeToggle dark={dark} onToggle={() => setDark((current) => !current)} />
        </div>
      </header>
      <main className="login-wrap login-main" id="main-content" tabIndex={-1}>
        <div className="login-shell">
          <div className="login-panel">
            <div className="login-column">{children}</div>
          </div>
          <LoginArtwork />
        </div>
      </main>
      <footer className="login-footer">
        <div className="login-wrap login-footer-inner">
          <span>{brandName}</span>
          <span>For employees with application access</span>
        </div>
      </footer>
    </div>
  );
}

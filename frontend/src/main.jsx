import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

function Login({ showRetry }) {
  return (
    <main>
      <h1>Employee sign in</h1>
      {showRetry && <p>Sign-in did not complete. Please try again.</p>}
      <form action="/api/auth/login" method="get">
        <button type="submit">Sign in</button>
      </form>
    </main>
  );
}

const root = createRoot(document.getElementById('root'));
const showRetry = Boolean(document.querySelector('meta[name="login-retry"][content="1"]'));

root.render(
  <StrictMode>
    <Login showRetry={showRetry} />
  </StrictMode>,
);

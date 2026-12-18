import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import Login from './pages/Login.jsx';

const root = createRoot(document.getElementById('root'));
const showRetry = Boolean(document.querySelector('meta[name="login-retry"][content="1"]'));

root.render(
  <StrictMode>
    <Login showRetry={showRetry} />
  </StrictMode>,
);

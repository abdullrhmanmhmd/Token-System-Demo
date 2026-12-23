import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './SentinelApp.jsx';
import './styles.css';
import './platform.css';

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

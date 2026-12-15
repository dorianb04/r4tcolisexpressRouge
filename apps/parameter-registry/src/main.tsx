import { createRoot } from 'react-dom/client';

import App from '@/App';
import { AuthProvider } from '@/hooks/AuthContext';
import { bootstrapAuth } from '@/services/bootstrap';

import './main.css';

const root = createRoot(document.getElementById('root')!);
try {
  const authService = await bootstrapAuth();
  root.render(<AuthProvider authService={authService}><App /></AuthProvider>);
} catch (error) {
  root.render(<main role="alert"><h1>Registre indisponible</h1>
    <p>{error instanceof Error ? error.message : 'Initialisation impossible.'}</p></main>);
}

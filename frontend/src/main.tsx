import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import { i18nReady } from './lib/i18n'
import App from './App.tsx'
import { reloadOnStaleChunk } from './lib/reload-on-stale-chunk'
// LuxForge fork, sign-in hook 9 (LUXFORGE.md): Foundations' sign-in in front of Securo with
// VITE_AUTH_MODE=luxforge; otherwise this renders Securo unchanged.
import { SignInGate } from '@/luxforge/sign-in'

reloadOnStaleChunk()

// Honour a persisted language before rendering any translated UI.
void i18nReady.then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <SignInGate>
        <App />
      </SignInGate>
    </StrictMode>,
  )
})

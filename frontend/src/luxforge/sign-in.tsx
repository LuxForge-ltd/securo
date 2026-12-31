/** Securo's own sign-in, unchanged. With `VITE_AUTH_MODE=luxforge`, `vite.config.ts` builds `frontend/luxforge/sign-in.tsx` in its place (see `mode.ts`). */
import type { ReactNode } from 'react'

export function SignInGate({ children }: { children: ReactNode }) {
  return <>{children}</>
}

export function AccountSettingsPage() {
  return null
}

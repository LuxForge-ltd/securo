/** Securo's sign-in pages in `AUTH_MODE=luxforge` (LuxForge fork, sign-in hook 12; see `mode.ts`). */
import { Navigate, Route } from 'react-router-dom'
import { LogOut } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useAuth } from '@/contexts/auth-context'
import { signOutOfGateway } from '@/luxforge/mode'

/**
 * Reached only when the Gateway has a session but Securo refused it: the account is closed, or an
 * older Securo account with the same email has not been moved yet. Foundations shows the sign-in
 * itself, so there is nothing to fill in here.
 */
export function GatewaySignInProblem() {
  const { user, isLoading } = useAuth()
  // Signed in and Securo opened the account: there is nothing to sign in to here.
  if (isLoading) return null
  if (user) return <Navigate to="/" replace />
  return (
    <div role="alert" className="flex min-h-dvh flex-col items-center justify-center gap-4 bg-background px-6 text-center">
      <div className="max-w-sm space-y-2">
        <h1 className="text-lg font-semibold">Securo could not open your account</h1>
        <p className="text-sm text-muted-foreground">
          You are signed in, but Securo cannot use this account yet. If you had a Securo account
          before, it has not been moved to this sign-in. Ask the person who runs Securo, or sign out
          and use another account.
        </p>
      </div>
      <div className="flex gap-2">
        <Button variant="outline" onClick={() => window.location.assign('/')}>Try again</Button>
        <Button onClick={() => void signOutOfGateway()}>
          <LogOut aria-hidden="true" />
          Sign out
        </Button>
      </div>
    </div>
  )
}

/** Replaces Securo's login, setup, registration and password pages: Foundations draws those. */
export function gatewaySignInRoutes() {
  return (
    <>
      <Route path="/login" element={<GatewaySignInProblem />} />
      <Route path="/setup" element={<Navigate to="/" replace />} />
      <Route path="/register" element={<Navigate to="/" replace />} />
      <Route path="/forgot-password" element={<Navigate to="/" replace />} />
      <Route path="/reset-password" element={<Navigate to="/" replace />} />
      <Route path="/auth/oidc/callback" element={<Navigate to="/" replace />} />
    </>
  )
}

/**
 * The Foundations screens in front of Securo (LuxForge fork, see `src/luxforge/mode.ts`). Built in only with
 * `VITE_AUTH_MODE=luxforge`, so `@luxforge/framework` is needed only then.
 */
import type { ReactNode } from 'react'
import { AuthGate } from '@luxforge/framework/auth'
import { SettingsPage, createAccountApi } from '@luxforge/framework/settings'
import { ShellLogo } from '@/components/shell-logo'
import { signOutOfGateway } from '@/luxforge/mode'
import './foundations.css'

const account = createAccountApi({ baseUrl: '/api/account/v1' })

/** Shows only Securo's brand and the Foundations sign-in until the Gateway has a session. */
export function SignInGate({ children }: { children: ReactNode }) {
  return (
    <AuthGate brand={{ name: 'Securo', icon: <ShellLogo size={32} /> }} publicPaths={['/i/*']}>
      {children}
    </AuthGate>
  )
}

/** Sign-in and security, sessions, contact details and the rest of the person's account. */
export function AccountSettingsPage() {
  return (
    <div className="mx-auto w-full max-w-5xl p-4">
      <SettingsPage account={account} initialSection="account.security" onSignedOut={() => void signOutOfGateway()} />
    </div>
  )
}

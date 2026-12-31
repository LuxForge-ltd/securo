/**
 * LuxForge fork, sign-in through the application's Gateway (LUXFORGE.md, docs/luxforge/adr/0010).
 *
 * `VITE_AUTH_MODE=luxforge` at build time: Foundations draws every screen before sign-in, the
 * Gateway's session cookie carries the person, and Securo's own login, registration, setup and
 * password pages are not used. Unset, nothing here changes Securo. This file imports nothing, so
 * it is part of every build; the Foundations screens live in `frontend/luxforge/` and are built in only
 * with the switch on (see `vite.config.ts` and `frontend/luxforge/`).
 */

export const gatewaySignIn = import.meta.env.VITE_AUTH_MODE === 'luxforge'

/** Stands in for Securo's bearer token: the Gateway's cookie is the real credential. */
export const GATEWAY_SESSION = 'luxforge-gateway-session'

/** Foundry refuses a cookie-authenticated write without it, so other sites cannot post. */
export const REQUEST_HEADER = 'X-LuxForge-Request'

/** Where the person manages their sign-in, passkeys and sessions (Foundations Settings). */
export const ACCOUNT_SETTINGS_PATH = '/account/settings'

/** Ends the Gateway session, then reloads so the sign-in screen shows. */
export async function signOutOfGateway(): Promise<void> {
  try {
    await fetch('/api/identity/sign-out', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', [REQUEST_HEADER]: '1' },
      body: '{}',
    })
  } finally {
    window.location.assign('/')
  }
}

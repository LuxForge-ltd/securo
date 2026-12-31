/** The account menu entry in `AUTH_MODE=luxforge` (LuxForge fork, sign-in hook 13; see `mode.ts`). */
import { KeyRound } from 'lucide-react'
import { DropdownMenuItem } from '@/components/ui/dropdown-menu'

/** Replaces Securo's password, two-step and passkey entries: Foundations Settings manages them. */
export function GatewayAccountMenuItem({ onSelect }: { onSelect: () => void }) {
  return (
    <DropdownMenuItem onClick={onSelect} className="flex items-center gap-2">
      <KeyRound size={14} />
      Sign-in and security
    </DropdownMenuItem>
  )
}

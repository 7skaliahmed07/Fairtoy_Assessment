import { Monitor, Moon, Sun } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useTheme } from '@/lib/theme'

const NEXT = { system: 'light', light: 'dark', dark: 'system' } as const
const ICON = { system: Monitor, light: Sun, dark: Moon }
const LABEL = { system: 'System theme', light: 'Light theme', dark: 'Dark theme' }

/** Cycles system, light, dark. */
export function ThemeToggle() {
  const { theme: t, setTheme } = useTheme()
  const Icon = ICON[t]
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={`${LABEL[t]}. Switch theme`} onClick={() => setTheme(NEXT[t])}>
          <Icon aria-hidden />
        </Button>
      </TooltipTrigger>
      <TooltipContent>{LABEL[t]}</TooltipContent>
    </Tooltip>
  )
}

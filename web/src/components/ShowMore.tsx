import { useState, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'

/** Lazy reveal for lists inside a page: first `step` items, then more on demand. */
export function ShowMore<T>({ items, step = 10, children }: { items: T[]; step?: number; children: (shown: T[]) => ReactNode }) {
  const [count, setCount] = useState(step)
  const rest = items.length - count
  return (
    <>
      {children(items.slice(0, count))}
      {rest > 0 && (
        <Button variant="ghost" size="sm" className="mt-2" onClick={() => setCount((c) => c + step)}>
          Show {Math.min(step, rest)} more ({rest} hidden)
        </Button>
      )}
    </>
  )
}

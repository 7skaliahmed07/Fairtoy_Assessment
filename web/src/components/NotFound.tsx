import { Link } from '@tanstack/react-router'
import { Button } from '@/components/ui/button'

export function NotFound({ what = 'page' }: { what?: string }) {
  return (
    <div className="mx-auto max-w-md py-24 text-center">
      <h1 className="text-2xl font-semibold">We couldn't find that {what}.</h1>
      <p className="mt-2 text-muted-foreground">The link may be wrong, or it belongs to another finisher.</p>
      <Button asChild className="mt-6">
        <Link to="/">Go to your toys</Link>
      </Button>
    </div>
  )
}

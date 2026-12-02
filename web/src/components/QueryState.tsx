import type { UseQueryResult } from '@tanstack/react-query'
import { AlertCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { ApiError } from '@/api/client'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

/** Every query renders through this: skeleton, error with retry, or the data. */
export function QueryState<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.isPending) {
    return (
      <div className="space-y-3" aria-busy="true" aria-label="Loading">
        <Skeleton className="h-8 w-1/3" />
        <Skeleton className="h-40 w-full" />
      </div>
    )
  }
  if (query.isError) {
    const e = query.error
    const missing = e instanceof ApiError && e.status === 404 // retrying can't help: offer a way back instead
    return (
      <Alert variant="destructive">
        <AlertCircle />
        <AlertTitle>{missing ? 'Not found' : 'Something went wrong'}</AlertTitle>
        <AlertDescription>
          <p>{e.message}</p>
          {missing ? (
            <Button variant="outline" size="sm" className="mt-2" onClick={() => history.back()}>
              Go back
            </Button>
          ) : (
            <Button variant="outline" size="sm" className="mt-2" onClick={() => query.refetch()}>
              Try again
            </Button>
          )}
        </AlertDescription>
      </Alert>
    )
  }
  return <>{children(query.data)}</>
}

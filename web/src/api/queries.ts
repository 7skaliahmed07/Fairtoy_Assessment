import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'
import { get, post } from './client'
import type {
  ActionPlan, AnalyticsReports, ExposureSummary, Finisher, FlagOut, FlagPreview, RetailerNotice, SupplierDetail, SupplierRow, ToyDetail, ToyRow, 
} from './types'



// Every finisher-scoped read lives under ['finisher', …] so one invalidation refreshes them all.
export const finishersQuery = queryOptions({
  queryKey: ['finishers'],
  queryFn: () => get<Finisher[]>('/finishers'),
  staleTime: Infinity,
})

export const summaryQuery = (fid: string) =>
  queryOptions({ queryKey: ['finisher', fid, 'summary'], queryFn: () => get<ExposureSummary>(`/finishers/${fid}/summary`) })

export const actionPlanQuery = (fid: string) =>
  queryOptions({ queryKey: ['finisher', fid, 'action-plan'], queryFn: () => get<ActionPlan>(`/finishers/${fid}/action-plan`) })

export const toysQuery = (fid: string) =>
  queryOptions({ queryKey: ['finisher', fid, 'toys'], queryFn: () => get<ToyRow[]>(`/finishers/${fid}/toys`) })

export const toyQuery = (fid: string, toyId: string) =>
  queryOptions({ queryKey: ['finisher', fid, 'toy', toyId], queryFn: () => get<ToyDetail>(`/finishers/${fid}/toys/${toyId}`) })

export const suppliersQuery = (fid: string) =>
  queryOptions({ queryKey: ['finisher', fid, 'suppliers'], queryFn: () => get<SupplierRow[]>(`/finishers/${fid}/suppliers`) })

export const supplierQuery = (fid: string, sid: string) =>
  queryOptions({
    queryKey: ['finisher', fid, 'supplier', sid],
    queryFn: () => get<SupplierDetail>(`/finishers/${fid}/suppliers/${sid}`),
  })

// Outside the ['finisher'] prefix on purpose: a successful flag must not refetch it.
export const previewQuery = (fid: string, sid: string, also: string[]) =>
  queryOptions({
    queryKey: ['flag-preview', fid, sid, also],
    queryFn: () =>
      get<FlagPreview>(`/finishers/${fid}/suppliers/${sid}/flag-preview${also.map((a, i) => `${i ? '&' : '?'}also=${a}`).join('')}`),
    staleTime: 0,
    gcTime: 0,
  })

export const retailerNoticeQuery = (fid: string) =>
  queryOptions({ queryKey: ['finisher', fid, 'retailer-notice'], queryFn: () => get<RetailerNotice>(`/finishers/${fid}/retailer-notice`) })

function useRefreshAfter<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSettled: () => qc.invalidateQueries({ queryKey: ['finisher'] }),
  })
}

export const useFlagSupplier = (sid: string) =>
  useRefreshAfter((v: { reason: string; flagged_by_finisher_id: string; also_flag: string[] }) =>
    post<{ flags: FlagOut[] }>(`/suppliers/${sid}/flag`, v),
  )

export const useVerifyFlag = (sid: string) =>
  useRefreshAfter((v: { finisher_id: string; note: string }) => post<FlagOut>(`/suppliers/${sid}/flag/verify`, v))

/** Retract (own unverified report), request clearance, or confirm another finisher's request: the API decides which. */
export const useClearFlag = (sid: string) =>
  useRefreshAfter((v: { finisher_id: string; clear_note: string }) => post<FlagOut>(`/suppliers/${sid}/flag/clear`, v))


export const analyticsReportsQuery = queryOptions({
  queryKey: ['analytics', 'reports'],
  queryFn: () => get<AnalyticsReports>('/analytics/reports'),
})
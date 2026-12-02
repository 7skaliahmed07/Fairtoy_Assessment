import { useQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { Flag, Loader2, Users } from 'lucide-react'
import { useState, type FormEvent, type ReactNode, type RefObject } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { previewQuery, useClearFlag, useFlagSupplier, useVerifyFlag } from '@/api/queries'
import type { FlagOut, FlagPreview, RelatedSupplier } from '@/api/types'
import { STATUS } from '@/components/status'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { fmtDelta, fmtUSDCompact, fmtUnitsCompact, plural } from '@/lib/format'

const MIN = 5
const MAX = 500

type Common = {
  supplierId: string
  supplierName: string
  finisherName: string
  returnFocus: RefObject<HTMLElement | null>
}

/** Shared shell: a Dialog + form whose close is locked while the request is in flight (04 §6.0). */
function FormDialog(props: {
  trigger: ReactNode
  title: string
  description: ReactNode
  label: string
  placeholder: string
  missing: string
  submit: string
  pendingText: string
  pending: boolean
  destructive?: boolean
  children?: ReactNode
  open: boolean
  setOpen: (o: boolean) => void
  onSubmit: (text: string) => void
  returnFocus: RefObject<HTMLElement | null>
}) {
  const [text, setText] = useState('')
  const [tried, setTried] = useState(false)
  const valid = text.trim().length >= MIN
  const lock = (e: Event) => props.pending && e.preventDefault()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    setTried(true)
    if (valid) props.onSubmit(text.trim())
  }

  return (
    <Dialog
      open={props.open}
      onOpenChange={(o) => {
        if (props.pending) return
        props.setOpen(o)
        if (!o) {
          setText('')
          setTried(false)
        }
      }}
    >
      <DialogTrigger asChild>{props.trigger}</DialogTrigger>
      <DialogContent
        className="sm:max-w-lg"
        onEscapeKeyDown={lock}
        onInteractOutside={lock}
        onCloseAutoFocus={(e) => {
          e.preventDefault()
          props.returnFocus.current?.focus()
        }}
      >
        <form onSubmit={submit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{props.title}</DialogTitle>
            <DialogDescription asChild>
              <div>{props.description}</div>
            </DialogDescription>
          </DialogHeader>
          {props.children}
          <div className="space-y-1.5">
            <Label htmlFor="flag-text">{props.label}</Label>
            <Textarea
              id="flag-text"
              autoFocus
              value={text}
              maxLength={MAX}
              placeholder={props.placeholder}
              aria-invalid={tried && !valid}
              aria-describedby="flag-text-help"
              onChange={(e) => setText(e.target.value)}
            />
            <div id="flag-text-help" className="flex justify-between text-xs text-muted-foreground">
              <span className="text-destructive">{tried && !valid ? props.missing : ''}</span>
              <span>
                {text.length} / {MAX}
              </span>
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" disabled={props.pending} onClick={() => props.setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant={props.destructive ? 'destructive' : 'default'} disabled={props.pending}>
              {props.pending ? <Loader2 className="animate-spin" aria-hidden /> : props.destructive && <Flag aria-hidden />}
              {props.pending ? props.pendingText : props.submit}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function FlagDialog(
  p: Common & { finisherId: string; usedByFinisher: number; related: RelatedSupplier[] },
) {
  const [open, setOpen] = useState(false)
  const [also, setAlso] = useState<string[]>([])
  const flag = useFlagSupplier(p.supplierId)
  const navigate = useNavigate()
  const preview = useQuery({ ...previewQuery(p.finisherId, p.supplierId, also), enabled: open })
  const flaggable = p.related.filter((r) => r.flag_status === null)
  const toggle = (sid: string, on: boolean) =>
    setAlso((a) => (on ? [...a, sid].sort() : a.filter((x) => x !== sid)))

  return (
    <FormDialog
      open={open}
      setOpen={(o) => {
        setOpen(o)
        if (!o) setAlso([])
      }}
      pending={flag.isPending}
      destructive
      returnFocus={p.returnFocus}
      trigger={
        <Button variant="destructive">
          <Flag aria-hidden /> Report child labour…
        </Button>
      }
      title={`Report ${p.supplierName} for child labour?`}
      description={
        <>
          The report counts for every finisher on FairToy straight away, marked <strong>Reported</strong> until a
          different finisher verifies it. You can retract it yourself while it is unverified.
        </>
      }
      label="Evidence (required, shown in history)"
      placeholder="e.g. Audit report AR-2026-114, Ningbo plant, minors on line 3"
      missing="Add the evidence so others can verify this report."
      submit={also.length ? `Report ${also.length + 1} suppliers` : `Report ${p.supplierName}`}
      pendingText="Reporting…"
      onSubmit={(reason) =>
        flag.mutate(
          { reason, flagged_by_finisher_id: p.finisherId, also_flag: also },
          {
            onSuccess: () => {
              setOpen(false)
              setAlso([])
              toast.success(`${p.supplierName}${also.length ? ` and ${plural(also.length, 'sister company', 'sister companies')}` : ''} reported. Exposure recalculated.`, {
                description: 'See what to recall, check and re-source.',
                action: {
                  label: 'Response plan',
                  onClick: () => navigate({ to: '/f/$finisherId', params: { finisherId: p.finisherId } }),
                },
              })
            },
            onError: (e) => {
              if (e instanceof ApiError && e.code === 'SUPPLIER_ALREADY_FLAGGED') {
                setOpen(false)
                toast.info(`${e.message}. Showing the latest status.`)
              } else toast.error(e.message)
            },
          },
        )
      }
    >
      {flaggable.length > 0 && (
        <fieldset className="space-y-2 rounded-lg border p-3 text-sm">
          <legend className="px-1 font-medium">Probable sister companies</legend>
          <p className="text-xs text-muted-foreground">
            Same name apart from the last word, so probably the same owner. Tick any you also have evidence against.
          </p>
          {flaggable.map((r) => (
            <label key={r.supplier_id} className="flex items-center gap-2">
              <input
                type="checkbox"
                className="size-4 accent-current"
                checked={also.includes(r.supplier_id)}
                onChange={(e) => toggle(r.supplier_id, e.target.checked)}
              />
              <span>
                {r.supplier_name} <span className="font-mono text-xs text-muted-foreground">{r.supplier_id}</span>
              </span>
              <span className="ml-auto text-xs text-muted-foreground">{plural(r.finisher_toy_count, 'of your toys', 'of your toys')}</span>
            </label>
          ))}
        </fieldset>
      )}
      <ImpactPreview
        state={preview}
        supplierName={also.length ? 'a supplier being reported' : p.supplierName}
        finisherName={p.finisherName}
        usedByFinisher={p.usedByFinisher + also.length}
      />
    </FormDialog>
  )
}

function ImpactPreview({
  state,
  supplierName,
  finisherName,
  usedByFinisher,
}: {
  state: { data?: FlagPreview; isPending: boolean; isError: boolean }
  supplierName: string
  finisherName: string
  usedByFinisher: number
}) {
  if (state.isPending) return <Skeleton className="h-28 w-full" aria-label="Calculating impact…" />
  if (state.isError || !state.data) {
    return (
      <Alert>
        <AlertDescription>Couldn't calculate the impact. You can still report; it is calculated after.</AlertDescription>
      </Alert>
    )
  }
  const { before, after, changed_toys, other_finishers } = state.data
  const others = other_finishers.reduce((n, f) => n + f.newly_confirmed + f.newly_possible, 0)
  const elsewhere = other_finishers.length > 0 && (
    <p className="flex items-start gap-1.5 text-xs">
      <Users className="mt-0.5 size-3.5 shrink-0" aria-hidden />
      <span>
        Also changes {plural(other_finishers.length, "other finisher's catalogue", "other finishers' catalogues")} (
        {plural(others, 'toy')}): {other_finishers.map((f) => f.finisher_name).join(', ')}.
      </span>
    </p>
  )
  if (usedByFinisher === 0 || changed_toys.length === 0) {
    return (
      <div className="space-y-2 rounded-lg border bg-muted/40 p-3 text-sm">
        <p>
          {usedByFinisher === 0
            ? `None of ${finisherName}'s toys use ${supplierName}.`
            : `${finisherName}'s toys using ${supplierName} are already Confirmed through other flags. No change for you.`}
        </p>
        {elsewhere}
      </div>
    )
  }
  const wasClean = before.CONFIRMED.toys === 0 && before.POSSIBLE.toys === 0
  const deltas = (['CONFIRMED', 'POSSIBLE'] as const)
    .map((st) => ({ st, d: after[st].toys - before[st].toys }))
    .filter(({ d }) => d !== 0)
    .map(({ st, d }) => `${fmtDelta(d)} ${STATUS[st].label}`)
    .join(', ')

  return (
    <div className="space-y-2 rounded-lg border bg-muted/40 p-3 text-sm">
      <p className="font-medium">After reporting, {finisherName} would have:</p>
      {(['CONFIRMED', 'POSSIBLE'] as const).map((st) => {
        const S = STATUS[st]
        const b = after[st]
        if (b.toys === 0) return null
        return (
          <div key={st}>
            <p className={`flex items-center gap-1.5 font-semibold ${S.text}`}>
              <S.icon className="size-4" aria-hidden />
              {plural(b.toys, 'toy')} {S.label} · {fmtUnitsCompact(b.units_per_year)} units/yr ·{' '}
              {fmtUSDCompact(b.annual_revenue_cents)} revenue/yr
            </p>
            <p className="pl-5.5 text-xs text-muted-foreground">
              {st === 'CONFIRMED'
                ? wasClean
                  ? `These toys contain a part that only ${supplierName} supplies. Retailers will halt all ${finisherName} orders until they are recalled.`
                  : 'These toys contain a part whose every source would be flagged. Retailers will halt orders until they are recalled.'
                : `These toys use a part that a flagged supplier and another supplier both make. We can't tell which one went into your toys.`}
            </p>
          </div>
        )
      })}
      <p className="text-xs">
        Change vs now: <span className="font-medium">{deltas}</span> · {plural(changed_toys.length, 'toy')} change
        status
      </p>
      {elsewhere}
    </div>
  )
}

/**
 * The review actions the acting finisher may take on an open flag. The API enforces the same rules;
 * this only avoids offering a button that would be refused, and says why.
 */
export function FlagReview(p: Common & { finisherId: string; flag: FlagOut; nameOf: (fid: string | null) => string }) {
  const { flag, finisherId: me } = p
  const reporter = flag.flagged_by_finisher_id
  if (flag.status === 'reported' && reporter === me) {
    return (
      <ClearForm {...p} trigger="Retract report…" title={`Retract your report on ${p.supplierName}?`}
        description="Use this if the report was made in error. It stops counting for every finisher straight away."
        submit="Retract report" done={`Report on ${p.supplierName} retracted. Exposure recalculated.`} />
    )
  }
  if (flag.status === 'reported') {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <VerifyForm {...p} />
        {reporter && <span className="text-xs text-muted-foreground">Only {p.nameOf(reporter)}, who reported it, can retract it.</span>}
      </div>
    )
  }
  const requester = flag.clear_requested_by_finisher_id
  if (!requester) {
    return (
      <ClearForm {...p} trigger="Request clearance…" title={`Request clearance of ${p.supplierName}?`}
        description="A verified flag is cleared by two finishers: you request it with the evidence, a different finisher confirms."
        submit="Request clearance" done={`Clearance requested. Another finisher must confirm it.`} />
    )
  }
  if (requester === me) {
    return <p className="text-sm text-muted-foreground">You requested clearance. Waiting for another finisher to confirm it.</p>
  }
  return (
    <ClearForm {...p} trigger="Confirm clearance…" title={`Confirm clearance of ${p.supplierName}?`}
      description={<>{p.nameOf(requester)} requested clearance: “{flag.clear_request_note}”. Confirming clears the flag for every finisher.</>}
      submit="Confirm clearance" done={`Flag on ${p.supplierName} cleared. Exposure recalculated.`} />
  )
}

function ClearForm(p: Common & { finisherId: string; trigger: string; title: string; description: ReactNode; submit: string; done: string }) {
  const [open, setOpen] = useState(false)
  const clear = useClearFlag(p.supplierId)
  return (
    <FormDialog
      open={open}
      setOpen={setOpen}
      pending={clear.isPending}
      returnFocus={p.returnFocus}
      trigger={<Button variant="outline">{p.trigger}</Button>}
      title={p.title}
      description={p.description}
      label="Note (required, shown in history)"
      placeholder="e.g. Remediation verified by third-party audit, report R-2026-31"
      missing="Add a note explaining why."
      submit={p.submit}
      pendingText="Saving…"
      onSubmit={(clear_note) =>
        clear.mutate(
          { finisher_id: p.finisherId, clear_note },
          {
            onSuccess: () => {
              setOpen(false)
              toast.success(p.done)
            },
            onError: (e) => {
              setOpen(false)
              toast.error(e instanceof ApiError && e.status === 409 ? `${e.message} Showing the latest status.` : e.message)
            },
          },
        )
      }
    />
  )
}

function VerifyForm(p: Common & { finisherId: string; nameOf: (fid: string | null) => string; flag: FlagOut }) {
  const [open, setOpen] = useState(false)
  const verify = useVerifyFlag(p.supplierId)
  return (
    <FormDialog
      open={open}
      setOpen={setOpen}
      pending={verify.isPending}
      returnFocus={p.returnFocus}
      trigger={<Button variant="outline">Verify report…</Button>}
      title={`Verify the report on ${p.supplierName}?`}
      description={<>Reported by {p.nameOf(p.flag.flagged_by_finisher_id)}: “{p.flag.reason}”. Verify only with your own evidence.</>}
      label="Your evidence (required, shown in history)"
      placeholder="e.g. Our own audit AR-2026-120 found the same"
      missing="Add your evidence."
      submit="Verify report"
      pendingText="Verifying…"
      onSubmit={(note) =>
        verify.mutate(
          { finisher_id: p.finisherId, note },
          {
            onSuccess: () => {
              setOpen(false)
              toast.success(`Report on ${p.supplierName} verified.`)
            },
            onError: (e) => {
              setOpen(false)
              toast.error(e.message)
            },
          },
        )
      }
    />
  )
}

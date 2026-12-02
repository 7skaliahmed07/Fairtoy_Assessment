import { useQuery } from '@tanstack/react-query'
import { Copy, Download, Mail } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { retailerNoticeQuery } from '@/api/queries'
import { QueryState } from '@/components/QueryState'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'

/** The notice a finisher sends retailers: recall list, toys on hold pending a check, what is unaffected. */
export function RetailerNoticeDialog({ finisherId }: { finisherId: string }) {
  const [open, setOpen] = useState(false)
  const notice = useQuery({ ...retailerNoticeQuery(finisherId), enabled: open })
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline">
          <Mail aria-hidden /> Retailer notice
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Notice for retailers</DialogTitle>
          <DialogDescription>
            Ready to send. It lists the toys to recall, the toys on hold while purchase records are checked, and how
            many are unaffected. The CSV has the same lists for their systems.
          </DialogDescription>
        </DialogHeader>
        <QueryState query={notice}>
          {(n) => (
            <div className="space-y-3">
              <pre className="max-h-[50dvh] overflow-auto rounded-lg border bg-muted/40 p-3 font-sans text-sm whitespace-pre-wrap">
                {n.text}
              </pre>
              <div className="flex flex-wrap justify-end gap-2">
                <Button variant="outline" asChild>
                  <a href={`/api/finishers/${finisherId}/retailer-notice.csv`} download>
                    <Download aria-hidden /> Download CSV
                  </a>
                </Button>
                <Button
                  onClick={() =>
                    navigator.clipboard.writeText(n.text).then(
                      () => toast.success('Notice copied.'),
                      () => toast.error('Copy failed. Select the text instead.'),
                    )
                  }
                >
                  <Copy aria-hidden /> Copy text
                </Button>
              </div>
            </div>
          )}
        </QueryState>
      </DialogContent>
    </Dialog>
  )
}

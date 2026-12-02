
import { useQuery } from '@tanstack/react-query'
import { analyticsReportsQuery } from '@/api/queries'
import { PageHeader } from '@/components/PageHeader'
import { QueryState } from '@/components/QueryState'

export function AnalyticsPage() {
  const reports = useQuery(analyticsReportsQuery)

  return (
    <QueryState query={reports}>
      {(data) => {
        // Find the latest assessment date
        const latestDate = data.toy_risk.reduce(
          (latest, toy) =>
            toy.assessment_date > latest
              ? toy.assessment_date
              : latest,
          ''
        )

        // Keep only records from the latest assessment
        const latestToys = data.toy_risk.filter(
          (toy) => toy.assessment_date === latestDate
        )

        return (
          <section className="space-y-8">
            <PageHeader
              title="Analytics"
              description="Supplier risk, toy exposure and historical risk trends across FairToy."
            />

            <section>
              <h2 className="mb-3 text-lg font-semibold">Supplier risk</h2>
              <p className="text-sm text-muted-foreground">
                {data.supplier_risk.length} suppliers assessed.
                {' '}
                {data.supplier_risk.filter((s) => s.active_flag).length} suppliers have active flags.
              </p>
            </section>

            <section>
              <h2 className="mb-3 text-lg font-semibold">Toy risk</h2>
              <div className="grid gap-3 sm:grid-cols-4">
                {(['CLEAR', 'POSSIBLE', 'CONFIRMED'] as const).map((status) => (
                  <div key={status} className="rounded-lg border p-4">
                    <p className="text-sm text-muted-foreground">{status}</p>
                    <p className="text-2xl font-semibold tabular-nums">
                      {latestToys.filter((toy) => toy.risk_status === status).length}
                    </p>
                  </div>
                ))}
                <div className="rounded-lg border p-4">
                  <p className="text-sm text-muted-foreground">Total toys</p>
                  <p className="text-2xl font-semibold tabular-nums">{latestToys.length}</p>
                </div>
              </div>
            </section>

            <section>
              <h2 className="mb-3 text-lg font-semibold">Historical trends</h2>
              {data.historical_trends.length === 0 ? (
                <p className="text-sm text-muted-foreground">No historical assessments available yet.</p>
              ) : (
                <div className="overflow-x-auto rounded-lg border">
                  <table className="w-full text-sm">
                    <thead className="bg-muted/50 text-left">
                      <tr>
                        <th className="p-3">Assessment date</th>
                        <th className="p-3 text-right">Total toys</th>
                        <th className="p-3 text-right">Clear</th>
                        <th className="p-3 text-right">Possible</th>
                        <th className="p-3 text-right">Confirmed</th>
                        <th className="p-3 text-right">Active suppliers</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.historical_trends.map((trend) => (
                        <tr key={trend.assessment_date} className="border-t">
                          <td className="p-3">{trend.assessment_date}</td>
                          <td className="p-3 text-right">{trend.total_toys}</td>
                          <td className="p-3 text-right">{trend.clear_toys}</td>
                          <td className="p-3 text-right">{trend.possible_toys}</td>
                          <td className="p-3 text-right">{trend.confirmed_toys}</td>
                          <td className="p-3 text-right">{trend.active_suppliers}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </section>
        )
      }}
    </QueryState>
  )
}

import { Card } from '../../components/ui'
import type { PaymentRow } from '../../types/billing'
import { formatDate, paymentStatusLabel } from '../../utils/billing'
import { formatMoney } from '../../utils/plans'

function describe(p: PaymentRow): string {
  const plan = p.plan_code ? p.plan_code.charAt(0).toUpperCase() + p.plan_code.slice(1) : 'Plan'
  return `${plan} ${p.provider === 'manual' ? 'prepaid pass' : 'subscription'}`
}

export function PaymentHistory({ payments }: { payments: PaymentRow[] }) {
  return (
    <Card title="Payment history">
      {payments.length === 0 ? (
        <p className="mb-0">No payments yet.</p>
      ) : (
        <div className="table-responsive">
          <table className="table align-middle mb-0">
            <caption className="visually-hidden">Your payments, newest first</caption>
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">For</th>
                <th scope="col">Amount</th>
                <th scope="col">Status</th>
                <th scope="col">Receipt</th>
              </tr>
            </thead>
            <tbody>
              {payments.map((p) => (
                <tr key={p.id}>
                  <td>{formatDate(p.paid_at ?? p.created_at)}</td>
                  <td>
                    {describe(p)}
                    {p.reference && <div className="small text-muted-sm">Ref {p.reference}</div>}
                  </td>
                  <td>{formatMoney(p.amount_minor, p.currency)}</td>
                  <td>
                    {paymentStatusLabel(p.status)}
                    {p.status === 'rejected' && p.review_note && <div className="small text-muted-sm">{p.review_note}</div>}
                    {p.status === 'failed' && p.failure_reason && <div className="small text-muted-sm">{p.failure_reason}</div>}
                  </td>
                  <td>
                    {p.invoice_url?.startsWith('https://') ? (
                      <a href={p.invoice_url} target="_blank" rel="noopener noreferrer">
                        View receipt
                        <span className="visually-hidden"> (opens in a new tab)</span>
                      </a>
                    ) : (
                      <span className="text-muted-sm">Not available</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

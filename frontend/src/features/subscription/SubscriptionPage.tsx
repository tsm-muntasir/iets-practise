import { useSearchParams } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { AsyncView, Card, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchCurrentSubscription, fetchPayments } from '../../services/billingApi'
import { fetchPlans } from '../../services/publicApi'
import { fetchAllowances, fetchMyPlan } from '../../services/usersApi'
import { describeAllowance } from '../../utils/allowances'
import { featureLines } from '../../utils/plans'
import { ManualOrderPanel } from './ManualOrderPanel'
import { PaymentHistory } from './PaymentHistory'
import { SubscriptionStatusCard } from './SubscriptionStatusCard'
import { UpgradeCard } from './UpgradeCard'

export function SubscriptionPage() {
  const mine = useAsync(fetchMyPlan)
  const plans = useAsync(fetchPlans)
  const allowances = useAsync(fetchAllowances)
  const billing = useAsync(fetchCurrentSubscription)
  const payments = useAsync(fetchPayments)
  const [params] = useSearchParams()
  const checkout = params.get('checkout')

  // After any change, everything that depends on the plan is read again from the server.
  const refresh = () => {
    mine.reload()
    allowances.reload()
    billing.reload()
    payments.reload()
  }
  const onPaidPlan = mine.data !== null && mine.data.plan_code !== 'free'

  return (
    <>
      <PageHeader title="Subscription" subtitle="Your plan and what it includes." />
      {checkout === 'success' &&
        mine.data !== null &&
        (onPaidPlan ? (
          <Alert kind="success">Your subscription is active. Thank you.</Alert>
        ) : (
          <Alert kind="info">
            We are waiting for the payment provider to confirm your payment. Your plan changes only when that confirmation arrives, which is
            usually within a minute.{' '}
            <button type="button" className="btn btn-link p-0 align-baseline" onClick={refresh}>
              Check again
            </button>
          </Alert>
        ))}
      {checkout === 'canceled' && <Alert kind="info">Checkout was canceled. You have not been charged.</Alert>}
      <AsyncView loading={mine.loading} error={mine.error} onRetry={mine.reload} label="Loading your plan">
        {mine.data && (
          <Card title="Current plan">
            <p className="h4 mb-1">{mine.data.plan_name}</p>
            {mine.data.source === 'plan+override' && (
              <p className="small text-muted-sm">Some limits on your account have been adjusted by our team.</p>
            )}
            <ul className="mb-0">
              {featureLines(mine.data.entitlements).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </Card>
        )}
      </AsyncView>
      <div className="mt-3">
        <AsyncView loading={allowances.loading} error={allowances.error} onRetry={allowances.reload} label="Loading your allowances">
          {allowances.data && (
            <Card title="Your allowance">
              <ul className="list-unstyled mb-0">
                {allowances.data.map((a) => {
                  const v = describeAllowance(a, new Date())
                  return (
                    <li key={v.key} className="allowance-row">
                      <div className="d-flex justify-content-between flex-wrap gap-1">
                        <span className="fw-semibold">{v.title}</span>
                        <span className={`allowance-${v.tone}`}>{v.remaining}</span>
                      </div>
                      <div
                        className="progress my-1"
                        role="progressbar"
                        aria-label={v.title}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={v.percentUsed}
                        aria-valuetext={v.usage}
                      >
                        <div className={`progress-bar allowance-bar-${v.tone}`} style={{ width: `${v.percentUsed}%` }} />
                      </div>
                      <div className="small text-muted-sm">
                        {v.usage}. {v.resets}
                      </div>
                    </li>
                  )
                })}
              </ul>
            </Card>
          )}
        </AsyncView>
      </div>
      <div className="mt-3">
        <AsyncView loading={billing.loading} error={billing.error} onRetry={billing.reload} label="Loading your subscription">
          {billing.data?.subscription && <SubscriptionStatusCard sub={billing.data.subscription} onChanged={refresh} />}
          {billing.data?.open_manual_order && (
            <div className="mt-3">
              <ManualOrderPanel
                order={billing.data.open_manual_order}
                instructions={billing.data.manual_payment_instructions}
                onChanged={refresh}
              />
            </div>
          )}
        </AsyncView>
      </div>
      <div className="mt-3">
        <AsyncView loading={plans.loading || billing.loading} error={plans.error ?? billing.error} onRetry={refresh} label="Loading plans">
          {plans.data && billing.data && <UpgradeCard plans={plans.data.plans} billing={billing.data} onChanged={refresh} />}
        </AsyncView>
      </div>
      <div className="mt-3">
        <AsyncView loading={payments.loading} error={payments.error} onRetry={payments.reload} label="Loading your payments">
          {payments.data && (payments.data.length > 0 || billing.data?.payments_enabled === true) && (
            <PaymentHistory payments={payments.data} />
          )}
        </AsyncView>
      </div>
    </>
  )
}

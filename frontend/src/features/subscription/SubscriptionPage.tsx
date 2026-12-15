import { Link } from 'react-router-dom'

import { AsyncView, Card, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchPlans } from '../../services/publicApi'
import { fetchMyPlan } from '../../services/usersApi'
import { featureLines } from '../../utils/plans'

export function SubscriptionPage() {
  const mine = useAsync(fetchMyPlan)
  const plans = useAsync(fetchPlans)

  return (
    <>
      <PageHeader title="Subscription" subtitle="Your plan and what it includes." />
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
        <AsyncView loading={plans.loading} error={plans.error} onRetry={plans.reload} label="Loading plans">
          {plans.data && (
            <Card title="Upgrades">
              {plans.data.payments_enabled ? (
                <p className="mb-0">Payments are enabled. <Link to="/pricing">See plans</Link>.</p>
              ) : (
                <p className="mb-0">
                  Paid plans are not open yet, so there is nothing to buy right now. You will see prices on the{' '}
                  <Link to="/pricing">plans page</Link> before they open.
                </p>
              )}
            </Card>
          )}
        </AsyncView>
      </div>
    </>
  )
}

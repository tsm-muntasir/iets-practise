import { Link } from 'react-router-dom'

import { AsyncView, Card, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchPlans } from '../../services/publicApi'
import { fetchAllowances, fetchMyPlan } from '../../services/usersApi'
import { describeAllowance } from '../../utils/allowances'
import { featureLines } from '../../utils/plans'

export function SubscriptionPage() {
  const mine = useAsync(fetchMyPlan)
  const plans = useAsync(fetchPlans)
  const allowances = useAsync(fetchAllowances)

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

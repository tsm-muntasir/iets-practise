import { Link } from 'react-router-dom'

import { AsyncView } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchPlans } from '../../services/publicApi'
import { PRICING_NOTE, featureLines, priceLines } from '../../utils/plans'
import { PageIntro } from './parts'

export function PricingPage() {
  const { data, loading, error, reload } = useAsync(fetchPlans)

  return (
    <>
      <PageIntro title="Plans">
        Start free. The limits below are the limits the service enforces.
      </PageIntro>
      <section className="container pb-5">
        <AsyncView loading={loading} error={error} onRetry={reload} label="Loading plans">
          {data && (
            <>
              {!data.payments_enabled && (
                <div className="alert alert-info" role="status">
                  Paid plans are not open yet. The Free plan is available now. We will publish prices here before paid plans open.
                </div>
              )}
              <div className="row g-3">
                {data.plans.map((plan) => {
                  const prices = priceLines(plan)
                  const isFree = plan.code === 'free'
                  return (
                    <div key={plan.code} className="col-md-4">
                      <article className="plan-card h-100" aria-labelledby={`plan-${plan.code}`}>
                        <h2 id={`plan-${plan.code}`} className="h5">{plan.name}</h2>
                        <p className="plan-price">
                          {isFree ? 'Free' : prices.length > 0 ? prices.join(' or ') : 'Price to be announced'}
                        </p>
                        <ul className="plan-features">
                          {featureLines(plan.entitlements).map((line) => (
                            <li key={line}>{line}</li>
                          ))}
                        </ul>
                        {isFree ? (
                          <Link to="/register" className="btn btn-primary w-100">Get started free</Link>
                        ) : (
                          <button type="button" className="btn btn-outline-secondary w-100" disabled>
                            Not available yet
                          </button>
                        )}
                      </article>
                    </div>
                  )
                })}
              </div>
              <p className="small text-muted-sm mt-4">{PRICING_NOTE}</p>
            </>
          )}
        </AsyncView>
      </section>
    </>
  )
}

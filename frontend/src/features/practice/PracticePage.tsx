import { Link } from 'react-router-dom'

import { AsyncView, Card, PageHeader } from '../../components/ui'
import { useAsync } from '../../hooks/useAsync'
import { fetchToday } from '../../services/learningApi'
import { describeStreak } from '../../utils/learning'

export function PracticePage() {
  const today = useAsync(fetchToday)
  const data = today.data
  return (
    <>
      <PageHeader title="Daily Practice" subtitle="A short plan for today, built from what you have actually done." />
      <AsyncView loading={today.loading} error={today.error} onRetry={today.reload} label="Preparing today’s plan">
        {data && (
          <>
            <Card title="Your streak">
              <p className="display-6 mb-1" aria-label={`${data.streak.current} day streak`}>
                {data.streak.current}
              </p>
              <p className="mb-1">{describeStreak(data.streak.current, data.streak.active_today)}</p>
              <p className="small text-muted-sm mb-0">
                Longest: {data.streak.longest}. Days practised this week: {data.streak.days_this_week}. Days follow your own time zone ({data.timezone}).
              </p>
            </Card>

            <div className="mt-3">
              <Card title="Today’s plan">
                <ul className="list-unstyled mb-3">
                  {data.tasks.map((t) => (
                    <li key={t.kind} className="d-flex flex-wrap justify-content-between align-items-center gap-2 py-2 border-bottom">
                      <div>
                        <div className="fw-semibold">
                          {t.title}
                          {t.done && <span className="badge text-bg-success ms-2">Done today</span>}
                        </div>
                        <div className="small text-muted-sm">
                          {t.reason} About {t.minutes} minutes.
                        </div>
                      </div>
                      <Link to={t.path} className={`btn btn-sm ${t.done ? 'btn-outline-secondary' : 'btn-primary'}`}>
                        {t.done ? 'Do it again' : 'Start'}
                        <span className="visually-hidden">: {t.title}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
                <p className="small text-muted-sm mb-0">
                  {data.minutes_left > 0 ? `About ${data.minutes_left} minutes left today. ` : ''}
                  Times are estimates.
                </p>
              </Card>
            </div>
          </>
        )}
      </AsyncView>
    </>
  )
}

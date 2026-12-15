import { Link } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { Card, EmptyState, PageHeader, Stat } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import {
  dailyGoalText,
  examCountdown,
  firstName,
  goalLabels,
  greeting,
  levelLabel,
  nextSteps,
  targetBandText,
} from '../../utils/dashboard'

const WEEK = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] as const

/**
 * The dashboard shows only what exists. Profile facts are real. Practice-based sections (reports,
 * weaknesses, activity) are empty because there is no practice data yet, and they say so instead of
 * showing sample numbers.
 */
export function AppHomePage() {
  const { user } = useAuth()
  if (!user) return null
  const now = new Date()
  const p = user.profile
  const countdown = examCountdown(p.exam_date, now)
  const steps = nextSteps(user)
  const planningIelts = p.ielts_status === 'preparing' || p.ielts_status === 'booked'

  return (
    <>
      <PageHeader
        title={greeting(firstName(p.full_name), now.getHours())}
        subtitle={countdown ?? 'Here is your learning plan.'}
        actions={
          <>
            <button type="button" className="btn btn-primary" disabled title="Practice opens in a coming release">
              Continue practising
            </button>
            <button type="button" className="btn btn-outline-primary" disabled title="The mock test opens in a coming release">
              Start IELTS mock test
            </button>
          </>
        }
      />
      <p className="text-muted-sm small mb-4">Practice modules are still being built. Everything below that depends on practice is empty for now.</p>

      {!user.email_verified && (
        <Alert kind="warning">
          Please confirm your email address. <Link to="/app/settings">Open Settings</Link> to resend the link.
        </Alert>
      )}

      <div className="row g-3 mb-3">
        <div className="col-md-6 col-xl-3">
          <Card title="Current level">
            <Stat label="Self-reported" value={levelLabel(p.current_level)} hint="From your set-up. Estimated bands come from practice." />
          </Card>
        </div>
        <div className="col-md-6 col-xl-3">
          <Card title="Target IELTS band">
            <Stat label={planningIelts ? (p.ielts_module === 'general' ? 'General Training' : 'Academic') : 'IELTS'} value={planningIelts ? targetBandText(p.target_band) : 'Not planned'} />
          </Card>
        </div>
        <div className="col-md-6 col-xl-3">
          <Card title="Daily study goal">
            <Stat label="Time you chose" value={dailyGoalText(p.daily_minutes)} hint="Practice time shows here once you start." />
          </Card>
        </div>
        <div className="col-md-6 col-xl-3">
          <Card title="Progress to target">
            <Stat label="Estimated band" value="No estimate yet" hint="Appears after your first mock test." />
          </Card>
        </div>
      </div>

      <div className="row g-3">
        <div className="col-lg-7">
          <Card title="Weekly activity">
            <div className="week-bars" role="img" aria-label="No practice recorded this week">
              {WEEK.map((d) => (
                <div key={d} className="week-bar">
                  <div className="week-bar-fill" style={{ height: '4px' }} />
                  <span className="small text-muted-sm">{d}</span>
                </div>
              ))}
            </div>
            <p className="small text-muted-sm mb-0 mt-2">0 minutes practised. Measured practice time will appear here.</p>
          </Card>
        </div>
        <div className="col-lg-5">
          <Card title="Recommended next steps">
            {steps.length === 0 ? (
              <EmptyState title="Nothing to suggest yet">Choose your goals in your learning plan to see suggestions.</EmptyState>
            ) : (
              <ul className="list-unstyled mb-0">
                {steps.map((s) => (
                  <li key={s.id} className="next-step">
                    <Link to={s.to} className="fw-semibold">{s.title}</Link>
                    <div className="small text-muted-sm">{s.detail}</div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="col-lg-6">
          <Card title="Recent speaking reports">
            <EmptyState title="No reports yet">Your mock test and tutor reports will be listed here.</EmptyState>
          </Card>
        </div>
        <div className="col-lg-6">
          <Card title="Weakness analysis">
            <EmptyState title="Not enough practice to analyse">We only name a weakness when your own answers show it.</EmptyState>
          </Card>
        </div>
        <div className="col-12">
          <Card title="Your goals">
            {user.goals.length === 0 ? (
              <p className="mb-0 text-muted-sm">No goals chosen yet. <Link to="/app/onboarding">Set up your plan</Link>.</p>
            ) : (
              <>
                <ul className="mb-2">
                  {goalLabels(user.goals).map((g) => <li key={g}>{g}</li>)}
                </ul>
                <Link to="/app/onboarding" className="small">Edit your learning plan</Link>
              </>
            )}
          </Card>
        </div>
      </div>
    </>
  )
}

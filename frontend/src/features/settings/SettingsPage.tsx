import { useState } from 'react'

import { PageHeader } from '../../components/ui'
import { DataSection } from './DataSection'
import { ProfileSection } from './ProfileSection'
import { SecuritySection } from './SecuritySection'

const TABS = [
  { id: 'profile', label: 'Profile' },
  { id: 'security', label: 'Security' },
  { id: 'data', label: 'Data and privacy' },
] as const

type TabId = (typeof TABS)[number]['id']

export function SettingsPage() {
  const [tab, setTab] = useState<TabId>('profile')

  return (
    <>
      <PageHeader title="Settings" subtitle="Your profile, preferences, security and data." />
      <div role="tablist" aria-label="Settings sections" className="settings-tabs mb-3">
        {TABS.map((t) => (
          <button
            key={t.id}
            id={`tab-${t.id}`}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`}
            tabIndex={tab === t.id ? 0 : -1}
            className={`settings-tab ${tab === t.id ? 'active' : ''}`}
            onClick={() => setTab(t.id)}
            onKeyDown={(e) => {
              const i = TABS.findIndex((x) => x.id === tab)
              if (e.key === 'ArrowRight') setTab(TABS[(i + 1) % TABS.length]?.id ?? tab)
              if (e.key === 'ArrowLeft') setTab(TABS[(i - 1 + TABS.length) % TABS.length]?.id ?? tab)
            }}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={0}>
        {tab === 'profile' && <ProfileSection />}
        {tab === 'security' && <SecuritySection />}
        {tab === 'data' && <DataSection />}
      </div>
    </>
  )
}

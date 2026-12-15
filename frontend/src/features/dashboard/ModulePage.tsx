import { Link } from 'react-router-dom'

import { Card, PageHeader } from '../../components/ui'
import type { ModuleInfo } from '../../content/navigation'

/** Honest page for a module that is not built yet. It says what is coming, and not a date. */
export function ModulePage({ module }: { module: ModuleInfo }) {
  return (
    <>
      <PageHeader title={module.label} subtitle={module.summary} />
      <Card title="Not available yet">
        <p>This part of SpeakMaster AI is being built and is not ready to use.</p>
        {module.willInclude.length > 0 && (
          <>
            <p className="fw-semibold mb-1">What it will include</p>
            <ul>
              {module.willInclude.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </>
        )}
        <Link to="/app" className="btn btn-outline-primary">Back to overview</Link>
      </Card>
    </>
  )
}

import { Link } from 'react-router-dom'

/** Shown next to a "you have used your allowance" message. It leads to the page that says honestly what is available. */
export function UpgradeLink() {
  return <Link to="/app/subscription">See your plan and upgrade options</Link>
}

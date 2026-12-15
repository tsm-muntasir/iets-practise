import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { Alert } from '../../components/feedback'
import { Card, ConfirmDialog } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { exportMyData, requestDeletion } from '../../services/usersApi'
import { describeAuthError } from '../../utils/authMessages'
import { downloadBlob } from '../../utils/download'
import { normalizeApiError } from '../../utils/errors'
import { formatDate } from '../../utils/format'

export function DataSection() {
  const { user, signOut } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const [exporting, setExporting] = useState(false)
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [passwordError, setPasswordError] = useState<string | undefined>()
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  if (!user) return null
  // Accounts created with Google only have no password to re-enter.
  const needsPassword = user.has_password

  async function doExport() {
    setExporting(true)
    try {
      downloadBlob(await exportMyData(), 'speakmaster-data-export.json')
      toast.success('Your data export was downloaded.')
    } catch (error) {
      toast.error(describeAuthError(normalizeApiError(error)))
    } finally {
      setExporting(false)
    }
  }

  function closeDialog() {
    setOpen(false)
    setPassword('')
    setPasswordError(undefined)
    setDeleteError(null)
  }

  async function confirmDelete() {
    if (needsPassword && !password) {
      setPasswordError('Enter your password to confirm.')
      return
    }
    setDeleting(true)
    setDeleteError(null)
    try {
      const result = await requestDeletion(needsPassword ? password : null)
      toast.info(`Your account is scheduled for deletion on ${formatDate(result.scheduled_for)}. We emailed you a link to cancel.`)
      await signOut()
      navigate('/login', { replace: true })
    } catch (error) {
      const apiError = normalizeApiError(error)
      if (apiError.code === 'invalid_password') setPasswordError('That password is not correct.')
      else setDeleteError(describeAuthError(apiError))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <>
      <Card title="Your data" className="mb-3">
        <p>
          Download a copy of the personal data we hold about you: your account, profile, preferences, goals, login history
          and activity log. Recordings, transcripts and progress will be included once those features exist.
        </p>
        <button type="button" className="btn btn-outline-primary" onClick={doExport} disabled={exporting} aria-busy={exporting}>
          {exporting && <span className="spinner-border spinner-border-sm me-2" aria-hidden="true" />}
          Download my data
        </button>
      </Card>

      <Card title="Delete account" className="danger-card">
        <p>
          Deleting your account removes your profile, preferences, goals and practice data. For 14 days it is switched off but
          can be restored from the link in the email we send you. After that it is permanently deleted, and this cannot be undone.
        </p>
        <button type="button" className="btn btn-outline-danger" onClick={() => setOpen(true)}>
          Delete my account
        </button>
      </Card>

      <ConfirmDialog
        open={open}
        title="Delete your account?"
        confirmLabel="Delete my account"
        danger
        busy={deleting}
        confirmDisabled={needsPassword && password.length === 0}
        onConfirm={confirmDelete}
        onCancel={closeDialog}
      >
        <p>You will be logged out everywhere now, and your account will be deleted in 14 days unless you cancel.</p>
        {deleteError && <Alert kind="danger">{deleteError}</Alert>}
        {needsPassword && (
          <div className="mb-0">
            <label htmlFor="delete-password" className="form-label fw-semibold">Enter your password to confirm</label>
            <input
              id="delete-password"
              type="password"
              autoComplete="current-password"
              className={`form-control${passwordError ? ' is-invalid' : ''}`}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={passwordError ? true : undefined}
              aria-describedby={passwordError ? 'delete-password-error' : undefined}
              disabled={deleting}
            />
            {passwordError && <div id="delete-password-error" className="field-error">{passwordError}</div>}
          </div>
        )}
      </ConfirmDialog>
    </>
  )
}

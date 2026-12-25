import { useEffect, useRef, useState } from 'react'
import {
  deleteUser,
  fetchAdminUser,
  issuePasswordReset,
  updateUserRole,
  updateUserStatus,
} from '../../api/admin.js'
import { errorMessage } from '../../api/client.js'
import { findDetectionClass } from '../../config/detection.js'
import { USER_ROLES } from '../../config/roles.js'
import { formatAgo, formatDate, formatDateTime, parseApiDate } from '../../utils/dates.js'
import Alert from '../Alert.jsx'
import Badge from '../Badge.jsx'
import Button from '../Button.jsx'
import FormField from '../FormField.jsx'
import SelectField from '../SelectField.jsx'
import { XIcon } from '../icons.jsx'

const SMALL = 'px-3 py-2 text-sm'

function Section({ title, children }) {
  return (
    <section aria-label={title} className="flex flex-col gap-3 border-t border-border pt-4">
      <h3 className="text-sm font-semibold text-fg">{title}</h3>
      {children}
    </section>
  )
}

function Fact({ label, children }) {
  return (
    <div>
      <dt className="text-xs text-fg-muted">{label}</dt>
      <dd className="mt-0.5 text-sm break-words text-fg">{children}</dd>
    </div>
  )
}

// The link carries the token after `#`. Browsers never send that part to a
// server, so it stays out of access logs.
const resetLink = (token) => `${window.location.origin}/reset-password#token=${encodeURIComponent(token)}`

function ResetLink({ reset }) {
  const [copied, setCopied] = useState(false)
  const link = resetLink(reset.token)

  async function copy() {
    try {
      await navigator.clipboard.writeText(link)
      setCopied(true)
    } catch {
      // No clipboard access (such as plain http). The field can be copied by hand.
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-fg-muted">
        Send this link to the user privately. It works once, expires in {reset.expires_in_minutes} minutes, and won’t be
        shown again after you close this window.
      </p>
      <div className="flex items-end gap-2">
        <div className="min-w-0 flex-1">
          <FormField id="reset-link" label="Reset link" readOnly value={link} onFocus={(event) => event.target.select()} />
        </div>
        <Button type="button" variant="secondary" onClick={copy}>
          {copied ? 'Copied' : 'Copy'}
        </Button>
      </div>
    </div>
  )
}

// One account: its details and what an admin can do to it. The server enforces
// every rule shown here; the dialog only explains them first.
//   onChanged() reloads the table and audit log; onForbidden() is a lost admin role.
function UserDialog({ userId, isSelf, onClose, onChanged, onForbidden }) {
  const dialogRef = useRef(null)
  const [user, setUser] = useState(null)
  const [role, setRole] = useState('')
  const [busy, setBusy] = useState(null) // the action being sent
  const [confirming, setConfirming] = useState(null) // 'deactivate' | 'delete'
  const [typedEmail, setTypedEmail] = useState('')
  const [reset, setReset] = useState(null)
  const [notice, setNotice] = useState(null) // { variant, text }

  useEffect(() => {
    // A native modal dialog: focus stays inside, Escape closes it, and focus
    // returns to the Manage button afterwards.
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  useEffect(() => {
    let active = true
    fetchAdminUser(userId)
      .then((data) => {
        if (!active) return
        setUser(data)
        setRole(data.role)
      })
      .catch((error) => {
        if (!active) return
        if (error?.response?.status === 403) onForbidden()
        else setNotice({ variant: 'error', text: errorMessage(error) })
      })
    return () => {
      active = false
    }
  }, [userId, onForbidden])

  // Sends one change. Returns its result, or undefined if it failed.
  async function run(action, request, success) {
    setBusy(action)
    setNotice(null)
    try {
      const result = await request()
      setConfirming(null)
      if (success) setNotice({ variant: 'success', text: success })
      onChanged()
      return result
    } catch (error) {
      if (error?.response?.status === 403) onForbidden()
      else setNotice({ variant: 'error', text: errorMessage(error) })
      return undefined
    } finally {
      setBusy(null)
    }
  }

  async function saveRole() {
    const updated = await run('role', () => updateUserRole(userId, role), `Role changed to ${role}.`)
    if (updated) setUser((current) => ({ ...current, ...updated }))
  }

  async function setActive(isActive) {
    const updated = await run(
      'status',
      () => updateUserStatus(userId, isActive),
      isActive ? 'Account reactivated.' : 'Account deactivated and signed out everywhere.',
    )
    if (!updated) return
    setUser((current) => ({ ...current, ...updated }))
    if (!isActive) setReset(null) // the server cancelled any unused link
  }

  async function createReset() {
    const issued = await run('reset', () => issuePasswordReset(userId))
    if (issued) setReset(issued)
  }

  async function remove(event) {
    event.preventDefault()
    if (await run('delete', () => deleteUser(userId, typedEmail.trim()))) onClose()
  }

  const emailMatches = user && typedEmail.trim().toLowerCase() === user.email.toLowerCase()

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="user-dialog-title"
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onClose()
      }}
      className="m-auto max-h-[90vh] w-[min(36rem,calc(100vw-2rem))] overflow-y-auto rounded-card border border-border bg-surface p-5 text-fg shadow-card backdrop:bg-black/60"
    >
      <div className="flex flex-col gap-4">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 id="user-dialog-title" className="text-lg font-semibold break-words">
              {user?.user_name ?? 'Account details'}
            </h2>
            {user && <p className="text-sm break-words text-fg-muted">{user.email}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={Boolean(busy)}
            aria-label="Close"
            className="rounded-control p-1.5 text-fg-muted transition-colors hover:bg-surface-raised hover:text-fg"
          >
            <XIcon className="h-5 w-5" />
          </button>
        </div>

        {notice && <Alert variant={notice.variant}>{notice.text}</Alert>}
        {!user && !notice && (
          <p role="status" className="py-6 text-center text-sm text-fg-muted">
            Loading account…
          </p>
        )}

        {user && (
          <>
            <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              <Fact label="Status">
                <Badge variant={user.is_active ? 'safe' : 'neutral'}>{user.is_active ? 'Active' : 'Inactive'}</Badge>
              </Fact>
              <Fact label="Role">{user.role}</Fact>
              <Fact label="Registered">{formatDate(parseApiDate(user.created_at))}</Fact>
              <Fact label="Last active">{formatAgo(parseApiDate(user.lastSeenAt))}</Fact>
              <Fact label="Prompts submitted">{user.promptsSubmitted}</Fact>
              <Fact label="Attacks detected">{user.attacksDetected}</Fact>
              <Fact label="Simulations started">{user.simulationsStarted}</Fact>
              <Fact label="Modules completed">{user.modulesCompleted}</Fact>
              <Fact label="Last prompt">{user.lastPromptAt ? formatDateTime(parseApiDate(user.lastPromptAt)) : 'None yet'}</Fact>
            </dl>

            <Section title="Latest analyses">
              {user.recentAnalyses.length === 0 ? (
                <p className="text-sm text-fg-muted">No prompts analysed yet.</p>
              ) : (
                <ul className="flex flex-col gap-2">
                  {user.recentAnalyses.map((analysis, index) => (
                    <li key={index} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                      <Badge variant={findDetectionClass(analysis.classification)?.variant}>{analysis.classification}</Badge>
                      <span className="text-fg-muted">
                        {[analysis.subtype, `${analysis.severity} severity`].filter(Boolean).join(', ')}
                      </span>
                      <span className="ml-auto text-xs text-fg-muted">{formatDateTime(parseApiDate(analysis.at))}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Section>

            {isSelf ? (
              <Alert variant="info">
                {user.isLastActiveAdmin
                  ? 'This is your account and the only active admin. Make someone else an admin so you’re not locked out.'
                  : 'This is your account. Another admin has to change its role, status or password.'}
              </Alert>
            ) : (
              <>
                <Section title="Role">
                  <div className="flex items-end gap-2">
                    <SelectField
                      id="user-role"
                      label="New role"
                      className="flex-1"
                      options={USER_ROLES}
                      value={role}
                      onChange={(event) => setRole(event.target.value)}
                      disabled={Boolean(busy)}
                    />
                    <Button type="button" variant="secondary" loading={busy === 'role'} disabled={role === user.role || Boolean(busy)} onClick={saveRole}>
                      Save role
                    </Button>
                  </div>
                  {role === 'admin' && user.role !== 'admin' && (
                    <p className="text-sm text-warning">
                      Admins can see every account and change or delete any of them, including yours.
                    </p>
                  )}
                </Section>

                <Section title="Access">
                  {!user.is_active ? (
                    <Button type="button" variant="secondary" className={`self-start ${SMALL}`} loading={busy === 'status'} disabled={Boolean(busy)} onClick={() => setActive(true)}>
                      Reactivate account
                    </Button>
                  ) : confirming === 'deactivate' ? (
                    <div className="flex flex-col gap-3">
                      <p className="text-sm text-fg-muted">
                        They’ll be signed out everywhere and can’t sign in until the account is reactivated. Nothing is deleted.
                      </p>
                      <div className="flex gap-2">
                        <Button type="button" variant="danger" className={SMALL} loading={busy === 'status'} disabled={Boolean(busy)} onClick={() => setActive(false)}>
                          Deactivate now
                        </Button>
                        <Button type="button" variant="ghost" className={SMALL} disabled={Boolean(busy)} onClick={() => setConfirming(null)}>
                          Cancel
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <Button type="button" variant="secondary" className={`self-start ${SMALL}`} disabled={Boolean(busy)} onClick={() => setConfirming('deactivate')}>
                      Deactivate account
                    </Button>
                  )}
                </Section>

                <Section title="Password">
                  {reset ? (
                    <ResetLink reset={reset} />
                  ) : (
                    <>
                      <p className="text-sm text-fg-muted">
                        {user.is_active
                          ? 'Creates a one-time link so the user can choose a new password. You never see it, and the current one works until then.'
                          : 'Reactivate this account before resetting its password.'}
                      </p>
                      <Button type="button" variant="secondary" className={`self-start ${SMALL}`} loading={busy === 'reset'} disabled={!user.is_active || Boolean(busy)} onClick={createReset}>
                        Create reset link
                      </Button>
                    </>
                  )}
                </Section>

                <Section title="Delete account">
                  {confirming === 'delete' ? (
                    <form onSubmit={remove} className="flex flex-col gap-3">
                      <p className="text-sm text-fg-muted">
                        This can’t be undone. The account, its simulation sessions and its learning progress are deleted.
                        Prompts it submitted are kept for system statistics, no longer linked to anyone.
                      </p>
                      <FormField
                        id="confirm-email"
                        label={`Type ${user.email} to confirm`}
                        value={typedEmail}
                        onChange={(event) => setTypedEmail(event.target.value)}
                        autoComplete="off"
                      />
                      <div className="flex gap-2">
                        <Button type="submit" variant="danger" className={SMALL} loading={busy === 'delete'} disabled={!emailMatches || Boolean(busy)}>
                          Delete permanently
                        </Button>
                        <Button type="button" variant="ghost" className={SMALL} disabled={Boolean(busy)} onClick={() => setConfirming(null)}>
                          Cancel
                        </Button>
                      </div>
                    </form>
                  ) : (
                    <Button type="button" variant="danger" className={`self-start ${SMALL}`} disabled={Boolean(busy)} onClick={() => setConfirming('delete')}>
                      Delete account
                    </Button>
                  )}
                </Section>
              </>
            )}
          </>
        )}
      </div>
    </dialog>
  )
}

export default UserDialog

import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { resetPassword } from '../api/auth.js'
import { errorMessage } from '../api/client.js'
import Alert from '../components/Alert.jsx'
import Button from '../components/Button.jsx'
import PasswordField from '../components/PasswordField.jsx'

const MIN_LENGTH = 8 // the sign-up rule; the server enforces it

function validate({ password, repeat }) {
  const errors = {}
  if (password.length < MIN_LENGTH) errors.password = `Use at least ${MIN_LENGTH} characters.`
  if (repeat !== password) errors.repeat = 'The passwords don’t match.'
  return errors
}

// Opened from a one-time link an admin created: /reset-password#token=…
function ResetPasswordPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [token] = useState(() => new URLSearchParams(location.hash.slice(1)).get('token') ?? '')
  const [values, setValues] = useState({ password: '', repeat: '' })
  const [submitted, setSubmitted] = useState(false)
  const [status, setStatus] = useState('idle') // idle | submitting | done
  const [error, setError] = useState('')

  // Take the token out of the address bar, so it isn't left in the history or
  // caught in a screenshot.
  useEffect(() => {
    if (location.hash) navigate(location.pathname, { replace: true })
  }, [location.hash, location.pathname, navigate])

  const errors = submitted ? validate(values) : {}
  const change = (event) => setValues({ ...values, [event.target.name]: event.target.value })

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmitted(true)
    if (Object.keys(validate(values)).length > 0) return
    setStatus('submitting')
    setError('')
    try {
      await resetPassword({ token, password: values.password })
      setStatus('done')
    } catch (failure) {
      setError(errorMessage(failure))
      setStatus('idle')
    }
  }

  let body
  if (status === 'done') {
    body = <Alert variant="success">Your password has been changed. Sign in with the new one.</Alert>
  } else if (!token) {
    body = <Alert variant="error">This reset link is incomplete. Open the full link, or ask an admin for a new one.</Alert>
  } else {
    body = (
      <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
        {error && <Alert variant="error">{error}</Alert>}
        <PasswordField id="password" name="password" label="New password" autoComplete="new-password" value={values.password} onChange={change} error={errors.password} />
        <PasswordField id="repeat" name="repeat" label="Repeat new password" autoComplete="new-password" value={values.repeat} onChange={change} error={errors.repeat} />
        <Button type="submit" loading={status === 'submitting'} className="mt-1 w-full">
          {status === 'submitting' ? 'Saving…' : 'Set new password'}
        </Button>
      </form>
    )
  }

  return (
    <>
      <title>Reset password · PromptShield</title>
      <h1 className="text-3xl font-bold tracking-tight text-fg">Choose a new password</h1>
      <p className="mt-2 text-fg-muted">This signs you out on every device.</p>
      <div className="mt-6">{body}</div>
      <p className="mt-6 text-center text-sm">
        <Link to="/login" className="font-medium text-accent underline-offset-4 transition-colors hover:text-fg hover:underline">
          Go to sign in
        </Link>
      </p>
    </>
  )
}

export default ResetPasswordPage

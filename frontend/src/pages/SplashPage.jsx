
import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'

import Logo from '../components/Logo.jsx'
import DefenseVisualization from '../components/DefenseVisualization.jsx'

function SplashPage() {
  const navigate = useNavigate()

  useEffect(() => {
    const timer = setTimeout(() => {
      navigate('/login', { replace: true })
    }, 3000)

    return () => clearTimeout(timer)
  }, [navigate])

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-canvas px-6 text-center">

      <div className="flex w-full flex-col items-center gap-8 animate-fade-in">

        {/* Original PromptShield logo and name */}
        <Logo />

        {/* Existing animated security scanner */}
        <div className="flex w-full max-w-sm items-center justify-center">
          <DefenseVisualization />
        </div>

        {/* Loading indicator and message */}
        <div
          className="flex items-center justify-center gap-3"
          role="status"
          aria-live="polite"
        >
          <span
            className="h-5 w-5 animate-spin rounded-full border-2 border-accent/20 border-t-accent"
            aria-hidden="true"
          />

          <span className="text-sm font-medium tracking-wide text-fg-muted">
            Initializing secure workspace...
          </span>
        </div>

      </div>

    </main>
  )
}

export default SplashPage

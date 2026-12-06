import { useEffect, useState } from 'react'
import { fetchProfile } from '../api/auth.js'

// The signed-in user's profile for the Profile page (Task 92), fetched fresh
// from GET /api/profile so a name or role change shows without signing out.
// toProfile() is the only place that reads the response.
//   status: 'loading' | 'success' | 'error'

// A User-model record → display fields. The role string is kept exactly as sent.
function toProfile(raw) {
  const joined = raw.created_at ? new Date(raw.created_at) : null

  return {
    sample: raw.sample === true,
    name: typeof raw.user_name === 'string' && raw.user_name.trim() !== '' ? raw.user_name.trim() : null,
    email: typeof raw.email === 'string' ? raw.email : null,
    role: typeof raw.role === 'string' && raw.role !== '' ? raw.role : null,
    joined: joined && !Number.isNaN(joined.getTime()) ? joined : null,
  }
}

export function useProfile() {
  const [state, setState] = useState({ status: 'loading', profile: null })

  useEffect(() => {
    let active = true
    fetchProfile()
      .then((raw) => {
        if (active) setState({ status: 'success', profile: toProfile(raw) })
      })
      .catch(() => {
        if (active) setState({ status: 'error', profile: null })
      })
    return () => {
      active = false
    }
  }, [])

  return state
}


import { useEffect, useState } from 'react'
import { fetchProfile } from '../api/auth.js'

// Convert the backend User record into display fields.
function toProfile(raw) {
  const joined = raw.created_at
    ? new Date(raw.created_at)
    : null

  return {
    sample: false,
    name:
      typeof raw.user_name === 'string' &&
      raw.user_name.trim() !== ''
        ? raw.user_name.trim()
        : null,
    email:
      typeof raw.email === 'string'
        ? raw.email
        : null,
    role:
      typeof raw.role === 'string' && raw.role !== ''
        ? raw.role
        : null,
    joined:
      joined && !Number.isNaN(joined.getTime())
        ? joined
        : null,
  }
}

export function useProfile() {
  const [state, setState] = useState({
    status: 'loading',
    profile: null,
  })

  useEffect(() => {
    let active = true

    fetchProfile()
      .then((raw) => {
        if (!active) return

        setState({
          status: 'success',
          profile: toProfile(raw),
        })
      })
      .catch(() => {
        if (!active) return

        setState({
          status: 'error',
          profile: null,
        })
      })

    return () => {
      active = false
    }
  }, [])

  return state
}

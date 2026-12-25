import { render } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthContext } from '../auth/context.js'

// Renders pages inside a router and a stand-in auth context, so a test
// exercises the real page while controlling who is signed in.
export function renderWithAuth(routes, { path = '/', auth = {} } = {}) {
  const value = {
    user: null,
    status: 'anonymous',
    isAuthenticated: false,
    isChecking: false,
    login: async () => {},
    logout: async () => {},
    ...auth,
  }
  return render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          {Object.entries(routes).map(([routePath, element]) => (
            <Route key={routePath} path={routePath} element={element} />
          ))}
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
}

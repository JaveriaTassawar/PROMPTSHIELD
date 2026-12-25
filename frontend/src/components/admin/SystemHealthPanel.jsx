const CHECKING = { status: 'Checking', tone: 'bg-fg-subtle', detail: 'Waiting for the health check.' }
const UNKNOWN = { status: 'Unknown', tone: 'bg-fg-subtle', detail: 'Can’t be checked while the backend is unreachable.' }
const up = (detail) => ({ status: 'Available', tone: 'bg-safe', detail })
const down = (status, detail) => ({ status, tone: 'bg-danger', detail })

function backendState(status) {
  if (status === 'checking') return CHECKING
  return status === 'reachable' ? up('Answered the health check.') : down('Unreachable', 'Didn’t answer. Is the backend running?')
}

function databaseState(status, health) {
  if (status === 'checking') return CHECKING
  if (!health) return UNKNOWN
  const name = health.database === 'postgresql' ? 'PostgreSQL' : 'SQLite'
  return health.database_available
    ? up(`${name} answered a test query.`)
    : down('Unavailable', `${name} couldn’t be read. Check the backend log and run the migrations.`)
}

function modelState(status, health) {
  if (status === 'checking') return CHECKING
  if (!health) return UNKNOWN
  if (health.model_available) return up('Model files and libraries are in place.')
  return health.model_configured
    ? down('Unavailable', 'A model path is set, but its files or the ML libraries are missing.')
    : { status: 'Not configured', tone: 'bg-warning', detail: 'No model path is set.' }
}

// Backend, database and model as three separate facts from GET /health: the
// API can be up while the model is not, and the panel must not blur the two.
function SystemHealthPanel({ status, health }) {
  const services = [
    { name: 'Backend API', ...backendState(status) },
    { name: 'Database', ...databaseState(status, health) },
    { name: 'Detection model', ...modelState(status, health) },
  ]
  return (
    <section aria-label="System health">
      <ul className="grid gap-x-8 gap-y-4 md:grid-cols-3">
        {services.map((service) => (
          <li key={service.name} aria-label={`${service.name}: ${service.status}`} className="flex gap-3">
            <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${service.tone}`} aria-hidden="true" />
            <div>
              <p className="text-sm text-fg">
                <span className="font-semibold">{service.name}</span> {service.status.toLowerCase()}
              </p>
              <p className="mt-0.5 text-xs text-fg-muted">{service.detail}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default SystemHealthPanel

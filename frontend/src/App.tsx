import { useEffect, useState } from 'react'
import { getHealth } from './api/client'

type Connection = 'checking' | 'connected' | 'failed'

const MESSAGES: Record<Connection, string> = {
  checking: 'Checking the connection to Django…',
  connected: 'Connected to Django.',
  failed: 'Could not reach Django. Is it running?',
}

export default function App() {
  const [connection, setConnection] = useState<Connection>('checking')

  // The empty list at the end means: run this once, when the page opens.
  useEffect(() => {
    getHealth()
      .then((health) => setConnection(health.status === 'ok' ? 'connected' : 'failed'))
      .catch(() => setConnection('failed'))
  }, [])

  return (
    <main className="page">
      <h1>Weather-Aware Truck Routing</h1>
      <p className={`connection connection-${connection}`} role="status">
        {MESSAGES[connection]}
      </p>
    </main>
  )
}

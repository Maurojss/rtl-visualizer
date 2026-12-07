import { useEffect } from 'react'
import Dashboard from './pages/Dashboard'
import Workspace from './components/Workspace'
import { useDeskStore } from './store/useDeskStore'
import { fetchExamples, fetchHealth } from './services/api'

export default function App() {
  const result = useDeskStore((s) => s.result)
  const setHealth = useDeskStore((s) => s.setHealth)
  const setExamples = useDeskStore((s) => s.setExamples)
  const setError = useDeskStore((s) => s.setError)

  useEffect(() => {
    let cancelled = false
    void (async () => {
      try {
        const health = await fetchHealth()
        if (!cancelled) setHealth(health)
      } catch {
        if (!cancelled) {
          setError(
            'A API não respondeu em /api. Suba o backend: uvicorn app.main:app --port 8000',
          )
        }
      }
      try {
        const examples = await fetchExamples()
        if (!cancelled) setExamples(examples)
      } catch {
        /* examples are optional at runtime */
      }
    })()
    return () => {
      cancelled = true
    }
  }, [setHealth, setExamples, setError])

  return result ? <Workspace /> : <Dashboard />
}

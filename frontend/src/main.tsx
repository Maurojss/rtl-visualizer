import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import WavePage from './pages/WavePage'
import './index.css'

const isWaveWindow = new URLSearchParams(window.location.search).has('wave')

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    {isWaveWindow ? <WavePage /> : <App />}
  </React.StrictMode>,
)

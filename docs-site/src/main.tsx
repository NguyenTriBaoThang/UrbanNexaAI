import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { Preferences } from './atlas/Prefs'
import './styles.css'
import './atlas/atlas.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Preferences><App /></Preferences>
  </StrictMode>,
)

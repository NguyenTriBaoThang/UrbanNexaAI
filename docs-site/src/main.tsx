import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { Preferences } from './atlas/Prefs'
import '@fontsource/be-vietnam-pro/400.css'
import '@fontsource/be-vietnam-pro/500.css'
import '@fontsource/be-vietnam-pro/600.css'
import '@fontsource/be-vietnam-pro/700.css'
import './styles.css'
import './atlas/atlas.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Preferences>
      <App />
    </Preferences>
  </StrictMode>,
)

import type { RouteObject } from 'react-router'

import { HomePage } from './pages/HomePage'

/** Seznam stránek aplikace. Sdílí ho prohlížečový router i testy. */
export const routes: RouteObject[] = [
  {
    path: '/',
    element: <HomePage />,
  },
]

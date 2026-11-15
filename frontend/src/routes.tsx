import type { RouteObject } from 'react-router'

import { RootLayout } from './layouts/RootLayout'
import { HomePage } from './pages/HomePage'

/** Seznam stránek aplikace. Sdílí ho prohlížečový router i testy. */
export const routes: RouteObject[] = [
  {
    element: <RootLayout />,
    children: [
      {
        path: '/',
        element: <HomePage />,
      },
    ],
  },
]

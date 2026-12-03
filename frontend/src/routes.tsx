import type { RouteObject } from 'react-router'

import { ProtectedRoute } from './features/auth/ProtectedRoute'
import { RootLayout } from './layouts/RootLayout'
import { AccountPage } from './pages/AccountPage'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'
import { MyProjectsPage } from './pages/MyProjectsPage'
import { NewProjectPage } from './pages/NewProjectPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { ProjectDetailPage } from './pages/ProjectDetailPage'
import { RegisterPage } from './pages/RegisterPage'
import { UiShowcasePage } from './pages/dev/UiShowcasePage'

/** Seznam stránek aplikace. Sdílí ho prohlížečový router i testy. */
export const routes: RouteObject[] = [
  {
    element: <RootLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      // Přehled UI komponent jen ve vývojovém režimu (v produkčním buildu se vynechá).
      ...(import.meta.env.DEV ? [{ path: '/dev/ui', element: <UiShowcasePage /> }] : []),
      {
        // Stránky jen pro přihlášené.
        element: <ProtectedRoute />,
        children: [
          { path: '/projects', element: <MyProjectsPage /> },
          { path: '/projects/new', element: <NewProjectPage /> },
          { path: '/projects/:projectId', element: <ProjectDetailPage /> },
          { path: '/account', element: <AccountPage /> },
        ],
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]

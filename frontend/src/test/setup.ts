// Společné nastavení testů: matchery jako toBeInTheDocument() a úklid DOM po každém testu.
import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(() => {
  cleanup()
})

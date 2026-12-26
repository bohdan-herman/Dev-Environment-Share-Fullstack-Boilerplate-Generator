import { useCallback } from 'react'

import { copyText } from '../../lib/clipboard'
import { useToast } from './useToast'

/** Zkopíruje text do schránky a oznámí, jak to dopadlo. */
export function useCopy() {
  const { showToast } = useToast()
  return useCallback(
    async (text: string, message: string) => {
      if (await copyText(text)) showToast(message)
      else showToast('Kopírování se nepovedlo. Označte text a zkopírujte ho ručně.', 'error')
    },
    [showToast],
  )
}

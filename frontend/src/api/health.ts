/** Volání health endpointů backendu. */

export type ServiceStatus = 'ok' | 'error'

export interface BackendStatus {
  server: ServiceStatus
  database: ServiceStatus
}

async function isOk(url: string, signal?: AbortSignal): Promise<boolean> {
  try {
    const response = await fetch(url, { signal })
    return response.ok
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    return false
  }
}

/** Zjistí, zda běží backend a zda je dostupná databáze. */
export async function fetchBackendStatus(signal?: AbortSignal): Promise<BackendStatus> {
  const server = await isOk('/api/health', signal)
  if (!server) return { server: 'error', database: 'error' }

  const database = await isOk('/api/health/db', signal)
  return { server: 'ok', database: database ? 'ok' : 'error' }
}

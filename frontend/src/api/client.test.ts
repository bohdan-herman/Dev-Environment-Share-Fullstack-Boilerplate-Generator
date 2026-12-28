import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiError, fetchCall, mockFetch, tokenResponse } from '../test/utils'
import {
  ApiError,
  apiFetch,
  getAccessToken,
  refreshAccessToken,
  setAccessToken,
  setSessionExpiredHandler,
} from './client'

beforeEach(() => {
  setAccessToken(null)
  setSessionExpiredHandler(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('apiFetch', () => {
  it('vrátí data z odpovědi a posílá cookie', async () => {
    const fetchMock = mockFetch({ '/api/data': { status: 200, body: { hodnota: 42 } } })

    await expect(apiFetch('/api/data')).resolves.toEqual({ hodnota: 42 })
    expect(fetchCall(fetchMock, 0).credentials).toBe('include')
  })

  it('pošle tělo jako JSON', async () => {
    const fetchMock = mockFetch({ 'POST /api/data': { status: 201, body: {} } })

    await apiFetch('/api/data', { method: 'POST', body: { jmeno: 'Jan' } })

    const call = fetchCall(fetchMock, 0)
    expect(call.method).toBe('POST')
    expect(call.headers['Content-Type']).toBe('application/json')
    expect(call.body).toEqual({ jmeno: 'Jan' })
  })

  it('přidá access token do hlavičky Authorization', async () => {
    const fetchMock = mockFetch({ '/api/data': { status: 200 } })
    setAccessToken('muj-token')

    await apiFetch('/api/data')

    expect(fetchCall(fetchMock, 0).headers.Authorization).toBe('Bearer muj-token')
  })

  it('bez tokenu ani s auth: false hlavičku Authorization neposílá', async () => {
    const fetchMock = mockFetch({ '/api/data': { status: 200 } })

    await apiFetch('/api/data')
    setAccessToken('muj-token')
    await apiFetch('/api/data', { auth: false })

    expect(fetchCall(fetchMock, 0).headers.Authorization).toBeUndefined()
    expect(fetchCall(fetchMock, 1).headers.Authorization).toBeUndefined()
  })

  it('odpověď 204 vrátí undefined', async () => {
    mockFetch({ 'DELETE /api/data': { status: 204 } })

    await expect(apiFetch('/api/data', { method: 'DELETE' })).resolves.toBeUndefined()
  })

  it('chybu backendu převede na ApiError', async () => {
    const details = [{ field: 'body.email', message: 'Neplatný e-mail' }]
    mockFetch({ '/api/data': apiError(422, 'validation_error', 'Neplatná data', details) })

    const error = await apiFetch('/api/data', { auth: false }).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 422, code: 'validation_error', message: 'Neplatná data' })
    expect((error as ApiError).fieldErrors).toEqual(details)
  })

  it('odpověď, která není JSON, převede na obecnou chybu', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('<html>Bad Gateway</html>', { status: 502 })),
    )

    await expect(apiFetch('/api/data')).rejects.toMatchObject({ status: 502, code: 'http_error' })
  })

  it('výpadek sítě převede na chybu network_error', async () => {
    mockFetch({ '/api/data': new TypeError('Failed to fetch') })

    await expect(apiFetch('/api/data')).rejects.toMatchObject({
      status: 0,
      code: 'network_error',
    })
  })
})

describe('obnovení přihlášení při 401', () => {
  it('obnoví token a požadavek zopakuje s novým tokenem', async () => {
    const fetchMock = mockFetch({
      '/api/data': [apiError(401, 'invalid_token'), { status: 200, body: { ok: true } }],
      'POST /api/auth/refresh': tokenResponse('novy-token'),
    })
    setAccessToken('prosly-token')

    await expect(apiFetch('/api/data')).resolves.toEqual({ ok: true })

    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchCall(fetchMock, 2).headers.Authorization).toBe('Bearer novy-token')
    expect(getAccessToken()).toBe('novy-token')
  })

  it('když obnovení selže, smaže token, ohlásí vypršení a vyhodí 401', async () => {
    mockFetch({
      '/api/data': apiError(401, 'invalid_token'),
      'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token'),
    })
    const onExpired = vi.fn()
    setSessionExpiredHandler(onExpired)
    setAccessToken('prosly-token')

    await expect(apiFetch('/api/data')).rejects.toMatchObject({ status: 401 })
    expect(getAccessToken()).toBeNull()
    expect(onExpired).toHaveBeenCalledOnce()
  })

  it('požadavek zopakuje jen jednou', async () => {
    const fetchMock = mockFetch({
      '/api/data': apiError(401, 'invalid_token'),
      'POST /api/auth/refresh': tokenResponse(),
    })

    await expect(apiFetch('/api/data')).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('souběžné požadavky s 401 sdílí jedno obnovení', async () => {
    const fetchMock = mockFetch({
      '/api/a': [apiError(401, 'invalid_token'), { status: 200 }],
      '/api/b': [apiError(401, 'invalid_token'), { status: 200 }],
      'POST /api/auth/refresh': tokenResponse(),
    })

    await Promise.all([apiFetch('/api/a'), apiFetch('/api/b')])

    const refreshCalls = fetchMock.mock.calls.filter(([url]) => url === '/api/auth/refresh')
    expect(refreshCalls).toHaveLength(1)
  })

  it('u požadavku s auth: false obnovení nezkouší', async () => {
    const fetchMock = mockFetch({
      'POST /api/auth/login': apiError(401, 'invalid_credentials'),
    })

    await expect(
      apiFetch('/api/auth/login', { method: 'POST', body: {}, auth: false }),
    ).rejects.toMatchObject({ code: 'invalid_credentials' })
    expect(fetchMock).toHaveBeenCalledOnce()
  })
})

describe('refreshAccessToken', () => {
  it.each([
    ['výpadek sítě', new TypeError('Failed to fetch'), 0],
    ['restart serveru', { status: 502 }, 502],
  ])('%s není vypršené přihlášení', async (_, failure, status) => {
    mockFetch({
      '/api/data': apiError(401, 'invalid_token'),
      'POST /api/auth/refresh': [failure, tokenResponse('novy-token')],
    })
    const onExpired = vi.fn()
    setSessionExpiredHandler(onExpired)

    await expect(apiFetch('/api/data')).rejects.toMatchObject({ status })
    expect(onExpired).not.toHaveBeenCalled()

    // Další pokus o obnovení už projde.
    await expect(refreshAccessToken()).resolves.toBe(true)
  })

  it('dvě karty neobnovují přihlášení najednou', async () => {
    const request = vi.fn((_name: string, action: () => Promise<unknown>) => action())
    vi.stubGlobal('navigator', { ...navigator, locks: { request } })
    mockFetch({ 'POST /api/auth/refresh': tokenResponse() })

    await expect(refreshAccessToken()).resolves.toBe(true)

    expect(request).toHaveBeenCalledOnce()
  })
})

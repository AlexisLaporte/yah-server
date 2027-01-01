import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, renderHook, waitFor } from '@testing-library/react'
import { createElement, type ReactNode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.resetModules() })

test.each([['/o/mare/groupe', true], ['/o/potager/groupe', false]])("sous %s, les gestes sur les personnes ne se montrent que dans la première organisation", async (path, expected) => {
  vi.stubGlobal('location', { pathname: path })
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify([{ href: '/o/mare', isHome: true }, { href: '/o/potager', isHome: false }])))
  const { useIsHome } = await import('@/api/members')
  const client = new QueryClient()
  const { result } = renderHook(() => useIsHome(), { wrapper: ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client }, children) })
  await waitFor(() => expect(client.getQueryData(['organisations'])).toBeTruthy())
  await waitFor(() => expect(result.current).toBe(expected))
})

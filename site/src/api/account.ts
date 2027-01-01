import { forgetInvites } from '@/lib/invites'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from './client'
import type { components } from './schema'

export type Settings = components['schemas']['Settings']
export type Rules = components['schemas']['Rules']
export type Archives = components['schemas']['Archives']

// Sans modèle déclaré : la forme de yah/account_page.py.
export type Account = { name: string; hasSpace: boolean; assistantAddress: string | null; assistants: { client: string; name: string; since: string | null }[]; mail: { address: string | null; isOn: boolean } | null }

export const useAccount = () => useQuery({ queryKey: ['account'], queryFn: () => get<Account>('/api/compte') })

export function useAccountAct() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (given: { client: string; isOpen: boolean } | { isOn: boolean }) => post<Account>('client' in given ? '/api/compte/assistant' : '/api/compte/courriel', given),
    onSuccess: after => client.setQueryData(['account'], after),
  })
}

export const useLeaveEverywhere = () => useMutation({ mutationFn: () => post<{ areDevicesSilent: boolean }>('/api/compte/sortir-partout'), onSuccess: after => { forgetInvites(); if (after.areDevicesSilent) location.assign('/entrer') } })

export const useSettings = () => useQuery({ queryKey: ['settings'], queryFn: () => get<Settings>('/api/settings') })
export const useArchives = () => useQuery({ queryKey: ['archives'], queryFn: () => get<Archives>('/api/archives') })

/** Un changement rend les réglages tels qu'ils sont après lui. */
export function useSettingsAct() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (given: { rules: Rules; version: number } | { on: boolean }) => post<Settings>('on' in given ? '/api/settings/pause' : '/api/settings', given),
    onSuccess: after => client.setQueryData(['settings'], after),
    onSettled: () => client.invalidateQueries(),
  })
}

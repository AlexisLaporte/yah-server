import type { ReactNode } from 'react'

const Icon = ({ children }: { children: ReactNode }) => (
  <svg aria-hidden width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{children}</svg>
)

export const Back = () => <Icon><path d="M15 5l-7 7 7 7" /></Icon>
export const Up = () => <Icon><path d="M12 19V5M6 11l6-6 6 6" /></Icon>

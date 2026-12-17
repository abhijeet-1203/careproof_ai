import { createContext, useContext, ReactNode } from 'react'

// The application presents one unified monitoring view across all observation sources.
export type AppMode = 'all' | 'demo' | 'live'

const Ctx = createContext<{ mode: AppMode; setMode: (m: AppMode) => void }>({ mode: 'all', setMode: () => {} })

export function ModeProvider({ children }: { children: ReactNode }) {
  return <Ctx.Provider value={{ mode: 'all', setMode: () => {} }}>{children}</Ctx.Provider>
}

export function useMode() { return useContext(Ctx) }

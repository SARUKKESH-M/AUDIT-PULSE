import { useEffect, useRef } from 'react'

export function useRefreshSignal(
  refreshSignal: number | undefined,
  callback: () => void | Promise<void>
): void {
  const lastSignalRef = useRef(refreshSignal ?? 0)
  const callbackRef = useRef(callback)
  callbackRef.current = callback

  useEffect(() => {
    const current = refreshSignal ?? 0
    if (current !== lastSignalRef.current) {
      lastSignalRef.current = current
      void callbackRef.current()
    }
  }, [refreshSignal])
}

import { useEffect, useRef, useState } from 'react'
import { KeyRound, Loader2, ShieldCheck, XCircle } from 'lucide-react'
import {
  fetchGoogleNonce,
  getGoogleClientId,
  loginWithGoogle,
  parseUtcTimestampMs,
  UnauthorizedError,
} from '../api'
import type { AuthSessionResponse } from '../types'

interface DemoAccessScreenProps {
  onUnlockDemoKey: (key: string) => Promise<void>
  onGoogleSession: (session: AuthSessionResponse) => void
  initialError?: string | null
}

async function waitForGsi(
  timeoutMs = 3000
): Promise<NonNullable<NonNullable<Window['google']>['accounts']>['id'] | null> {
  const deadline = Date.now() + timeoutMs
  while (Date.now() <= deadline) {
    const gsi = window.google?.accounts?.id
    if (gsi) {
      return gsi
    }
    await new Promise((resolve) => window.setTimeout(resolve, 50))
  }
  return null
}

export default function DemoAccessScreen({
  onUnlockDemoKey,
  onGoogleSession,
  initialError = null,
}: DemoAccessScreenProps) {
  const [keyInput, setKeyInput] = useState('')
  const [submittingKey, setSubmittingKey] = useState(false)
  const [googleLoading, setGoogleLoading] = useState(false)
  const [showGoogleFallbackBtn, setShowGoogleFallbackBtn] = useState(false)
  const [error, setError] = useState<string | null>(initialError)

  const googleBtnRef = useRef<HTMLDivElement | null>(null)
  const signInRequestInFlightRef = useRef(false)
  const activeNonceRef = useRef<string | null>(null)
  const nonceExpiresAtMsRef = useRef<number | null>(null)
  const nonceSubmittedRef = useRef(false)
  const fallbackRenderedNonceRef = useRef<string | null>(null)

  useEffect(() => {
    setError(initialError)
  }, [initialError])

  function clearGoogleFallback(message?: string) {
    activeNonceRef.current = null
    nonceExpiresAtMsRef.current = null
    fallbackRenderedNonceRef.current = null
    if (googleBtnRef.current) {
      googleBtnRef.current.innerHTML = ''
    }
    setShowGoogleFallbackBtn(false)
    if (message !== undefined) {
      setError(message)
    }
  }

  useEffect(() => {
    if (!showGoogleFallbackBtn) {
      return
    }

    const container = googleBtnRef.current
    const gsi = window.google?.accounts?.id
    const nonce = activeNonceRef.current
    const expiresAtMs = nonceExpiresAtMsRef.current

    if (!nonce || expiresAtMs === null || Number.isNaN(expiresAtMs) || Date.now() >= expiresAtMs) {
      clearGoogleFallback(
        'Your Google sign-in nonce expired. Click Continue with Google to retry.'
      )
      return
    }

    if (
      container &&
      gsi?.renderButton &&
      fallbackRenderedNonceRef.current !== nonce
    ) {
      fallbackRenderedNonceRef.current = nonce
      container.innerHTML = ''
      gsi.renderButton(container, {
        theme: 'outline',
        size: 'large',
        text: 'continue_with',
        width: 320,
      })
    }

    const remainingMs = Math.max(0, expiresAtMs - Date.now())
    const timerId = window.setTimeout(() => {
      clearGoogleFallback(
        'Your Google sign-in nonce expired. Click Continue with Google to retry.'
      )
    }, remainingMs)

    return () => {
      window.clearTimeout(timerId)
    }
  }, [showGoogleFallbackBtn])

  async function handleGoogleSignIn() {
    if (signInRequestInFlightRef.current || googleLoading || submittingKey) {
      return
    }

    const clientId = getGoogleClientId()
    if (!clientId) {
      setError(
        'Google Sign-In is not configured (VITE_GOOGLE_CLIENT_ID missing). Use the temporary demo key below if available.'
      )
      return
    }

    signInRequestInFlightRef.current = true
    setGoogleLoading(true)
    clearGoogleFallback()
    setError(null)

    try {
      const gsi = await waitForGsi()
      if (!gsi) {
        setError(
          'Google Sign-In script failed to load. Check network access or disable script blockers.'
        )
        setGoogleLoading(false)
        signInRequestInFlightRef.current = false
        return
      }

      const { nonce, expires_at } = await fetchGoogleNonce()
      const parsedExpiryMs = parseUtcTimestampMs(expires_at)
      if (!nonce || Number.isNaN(parsedExpiryMs) || parsedExpiryMs <= Date.now()) {
        clearGoogleFallback(
          'Received an invalid or expired login nonce. Please click Continue with Google to retry.'
        )
        setGoogleLoading(false)
        signInRequestInFlightRef.current = false
        return
      }

      activeNonceRef.current = nonce
      nonceExpiresAtMsRef.current = parsedExpiryMs
      nonceSubmittedRef.current = false
      fallbackRenderedNonceRef.current = null

      gsi.initialize({
        client_id: clientId,
        nonce,
        ux_mode: 'popup',
        use_fedcm_for_prompt: true,
        callback: async (credentialResponse) => {
          const idToken = credentialResponse?.credential?.trim()
          if (!idToken) {
            clearGoogleFallback('Google did not return an ID token.')
            setGoogleLoading(false)
            return
          }

          if (nonceSubmittedRef.current || activeNonceRef.current !== nonce) {
            return
          }

          const currentExpiryMs = nonceExpiresAtMsRef.current
          if (
            currentExpiryMs === null ||
            Number.isNaN(currentExpiryMs) ||
            Date.now() >= currentExpiryMs
          ) {
            clearGoogleFallback(
              'Your Google sign-in nonce expired. Click Continue with Google to retry.'
            )
            setGoogleLoading(false)
            return
          }

          nonceSubmittedRef.current = true
          activeNonceRef.current = null
          setGoogleLoading(true)
          setError(null)
          try {
            const session = await loginWithGoogle(idToken, nonce)
            clearGoogleFallback()
            onGoogleSession(session)
          } catch (err) {
            if (err instanceof UnauthorizedError) {
              clearGoogleFallback(
                err.message ||
                  'Google sign-in could not be verified. Click Continue with Google to retry.'
              )
            } else {
              clearGoogleFallback(
                err instanceof Error
                  ? err.message
                  : 'Unable to complete Google sign-in.'
              )
            }
          } finally {
            setGoogleLoading(false)
          }
        },
      })

      gsi.prompt((notification) => {
        if (
          notification?.isNotDisplayed?.() ||
          notification?.isSkippedMoment?.()
        ) {
          setGoogleLoading(false)
          const currentExpiryMs = nonceExpiresAtMsRef.current
          if (
            currentExpiryMs === null ||
            Number.isNaN(currentExpiryMs) ||
            Date.now() >= currentExpiryMs
          ) {
            clearGoogleFallback(
              'Your Google sign-in nonce expired. Click Continue with Google to retry.'
            )
            return
          }
          setShowGoogleFallbackBtn(true)
          setError(
            'Browser suppressed the Google One Tap prompt. Click the Sign in with Google button below to continue.'
          )
        } else if (
          notification?.isDismissedMoment?.() &&
          notification.getDismissedReason?.() !== 'credential_returned'
        ) {
          setGoogleLoading(false)
        }
      })
    } catch (err) {
      clearGoogleFallback(
        err instanceof Error
          ? err.message
          : 'Unable to initialize Google sign-in.'
      )
      setGoogleLoading(false)
    } finally {
      signInRequestInFlightRef.current = false
    }
  }

  async function handleDemoKeySubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = keyInput.trim()
    if (!trimmed) {
      setError('Please enter the demo access key.')
      return
    }

    setSubmittingKey(true)
    setError(null)
    try {
      await onUnlockDemoKey(trimmed)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setError('Invalid demo access key. Please verify the key and try again.')
      } else {
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to verify demo access key.'
        )
      }
    } finally {
      setSubmittingKey(false)
    }
  }

  return (
    <div className="min-h-screen bg-cream text-navy flex items-center justify-center px-4 sm:px-6 py-10">
      <div className="w-full max-w-md bg-paper rounded-lg shadow-sm border border-edge p-6 sm:p-8 space-y-6">
        <div className="flex items-center gap-3">
          <ShieldCheck className="w-8 h-8 text-amber shrink-0" />
          <div>
            <h1 className="text-2xl font-bold text-navy leading-tight">
              AuditPulse
            </h1>
            <p className="text-sm text-muted">
              Protected Hackathon Demo Access
            </p>
          </div>
        </div>

        <p className="text-sm text-muted leading-relaxed">
          Sign in with your Google account to access the Continuous GRC
          dashboard. Only your short-lived AuditPulse session token is kept in{' '}
          <code className="text-navy font-semibold">sessionStorage</code> for
          this browser tab.
        </p>

        {error && (
          <div
            role="alert"
            className="bg-fail text-white px-4 py-3 rounded-lg text-sm font-medium flex items-center gap-2"
          >
            <XCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="space-y-3">
          <button
            type="button"
            onClick={() => void handleGoogleSignIn()}
            disabled={googleLoading || submittingKey}
            className="w-full inline-flex items-center justify-center gap-2.5 px-4 py-2.5 rounded border border-edge bg-cream text-navy text-sm font-semibold hover:border-amber disabled:opacity-50"
          >
            {googleLoading ? (
              <Loader2 className="w-4 h-4 animate-spin text-amber" />
            ) : (
              <span
                aria-hidden="true"
                className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-paper border border-edge text-xs font-bold text-navy"
              >
                G
              </span>
            )}
            {googleLoading ? 'Signing in with Google...' : 'Continue with Google'}
          </button>

          {showGoogleFallbackBtn && (
            <div
              ref={googleBtnRef}
              data-testid="google-fallback-container"
              className="flex justify-center pt-1"
            />
          )}
        </div>

        <div className="relative flex items-center py-1">
          <div className="flex-grow border-t border-edge" />
          <span className="px-3 text-xs text-muted uppercase tracking-wide">
            Or temporary demo key
          </span>
          <div className="flex-grow border-t border-edge" />
        </div>

        <form onSubmit={(e) => void handleDemoKeySubmit(e)} className="space-y-4">
          <div>
            <label
              htmlFor="demo-access-key"
              className="block text-xs font-semibold uppercase tracking-wide text-muted mb-1.5"
            >
              Demo Access Key
            </label>
            <div className="relative">
              <KeyRound className="w-4 h-4 text-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                id="demo-access-key"
                type="password"
                value={keyInput}
                onChange={(e) => setKeyInput(e.target.value)}
                placeholder="Enter demo access key"
                autoComplete="off"
                className="w-full pl-9 pr-3 py-2 rounded border border-edge bg-cream text-navy text-sm focus:outline-none focus:border-amber"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submittingKey || googleLoading}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded bg-amber text-white text-sm font-semibold hover:bg-amber/90 disabled:opacity-50"
          >
            {submittingKey && <Loader2 className="w-4 h-4 animate-spin" />}
            {submittingKey ? 'Verifying...' : 'Unlock Demo'}
          </button>
        </form>

        <p className="text-xs text-muted border-t border-edge pt-4">
          Controlled demo environment only — do not upload confidential data.
        </p>
      </div>
    </div>
  )
}

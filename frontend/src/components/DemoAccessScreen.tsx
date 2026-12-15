import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Lock, ShieldCheck } from 'lucide-react'
import {
  fetchGoogleNonce,
  getGoogleClientId,
  loginWithGoogle,
  parseUtcTimestampMs,
  UnauthorizedError,
} from '../api'
import type { AuthSessionResponse } from '../types'
import { AlertBanner, Badge, Button, Card } from './ui'

interface LoginScreenProps {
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

const TRUST_PILLARS = [
  {
    title: 'Tamper-Evident Evidence Ledger',
    detail: 'Hash-chained append-only storage with verifiable Merkle roots.',
  },
  {
    title: 'Cross-Framework Mapping',
    detail: 'Reconciles ISO/IEC 27001:2022 and India DPDP Act 2023 controls.',
  },
  {
    title: 'Human-in-the-Loop Sign-Off',
    detail: 'Risk-scored findings require explicit reviewer accountability.',
  },
] as const

export function computeGisButtonWidth(containerWidth: number): number {
  return Math.min(320, Math.max(220, Math.floor(containerWidth)))
}

export default function DemoAccessScreen({
  onGoogleSession,
  initialError = null,
}: LoginScreenProps) {
  const [googleLoading, setGoogleLoading] = useState(false)
  const [showGoogleFallbackBtn, setShowGoogleFallbackBtn] = useState(false)
  const [error, setError] = useState<string | null>(initialError)

  const googleBtnRef = useRef<HTMLDivElement | null>(null)
  const signInRequestInFlightRef = useRef(false)
  const activeNonceRef = useRef<string | null>(null)
  const nonceExpiresAtMsRef = useRef<number | null>(null)
  const nonceSubmittedRef = useRef(false)
  const fallbackRenderedNonceRef = useRef<string | null>(null)
  const fallbackRenderedWidthRef = useRef<number | null>(null)

  useEffect(() => {
    setError(initialError)
  }, [initialError])

  function clearGoogleFallback(message?: string) {
    activeNonceRef.current = null
    nonceExpiresAtMsRef.current = null
    fallbackRenderedNonceRef.current = null
    fallbackRenderedWidthRef.current = null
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

    if (
      !nonce ||
      expiresAtMs === null ||
      Number.isNaN(expiresAtMs) ||
      Date.now() >= expiresAtMs
    ) {
      clearGoogleFallback(
        'Your Google sign-in nonce expired. Click Continue with Google to retry.'
      )
      return
    }

    const renderFallbackButton = () => {
      const currentNonce = activeNonceRef.current
      const currentExpiry = nonceExpiresAtMsRef.current
      if (
        !container ||
        !gsi?.renderButton ||
        !currentNonce ||
        currentNonce !== nonce ||
        currentExpiry === null ||
        Number.isNaN(currentExpiry) ||
        Date.now() >= currentExpiry
      ) {
        return
      }

      const nextWidth = computeGisButtonWidth(container.clientWidth)
      if (
        fallbackRenderedNonceRef.current === currentNonce &&
        fallbackRenderedWidthRef.current === nextWidth
      ) {
        return
      }

      fallbackRenderedNonceRef.current = currentNonce
      fallbackRenderedWidthRef.current = nextWidth
      container.innerHTML = ''
      gsi.renderButton(container, {
        theme: 'outline',
        size: 'large',
        text: 'continue_with',
        width: nextWidth,
      })
    }

    renderFallbackButton()

    let observer: ResizeObserver | null = null
    let resizeFallbackAttached = false
    if (container && typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(() => {
        renderFallbackButton()
      })
      observer.observe(container)
    } else if (container) {
      resizeFallbackAttached = true
      window.addEventListener('resize', renderFallbackButton)
    }

    const remainingMs = Math.max(0, expiresAtMs - Date.now())
    const timerId = window.setTimeout(() => {
      clearGoogleFallback(
        'Your Google sign-in nonce expired. Click Continue with Google to retry.'
      )
    }, remainingMs)

    return () => {
      window.clearTimeout(timerId)
      observer?.disconnect()
      if (resizeFallbackAttached) {
        window.removeEventListener('resize', renderFallbackButton)
      }
    }
  }, [showGoogleFallbackBtn])

  async function handleGoogleSignIn() {
    if (signInRequestInFlightRef.current || googleLoading) {
      return
    }

    const clientId = getGoogleClientId()
    if (!clientId) {
      setError(
        'Google Sign-In is not configured (VITE_GOOGLE_CLIENT_ID missing). Please contact the administrator.'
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

  return (
    <div className="min-h-screen bg-pearl text-obsidian flex items-center justify-center p-4 sm:p-6 lg:p-10">
      <div className="w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 rounded-xl overflow-hidden shadow-elevated border border-obsidian/15 bg-surface">
        <section className="lg:col-span-7 bg-obsidian text-surface p-7 sm:p-10 flex flex-col justify-between gap-8">
          <div className="space-y-6">
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-lg bg-accent/20 border border-accent/60 flex items-center justify-center shrink-0">
                  <ShieldCheck className="w-5 h-5 text-accent" />
                </div>
                <div>
                  <span className="font-display text-lg font-bold tracking-tight text-surface block">
                    AuditPulse
                  </span>
                  <span className="text-xs text-cream/85">
                    Continuous GRC Platform
                  </span>
                </div>
              </div>

              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-deepgreen text-surface text-[11px] font-semibold">
                <Lock className="w-3 h-3" />
                Zero-Trust Auth
              </span>
            </div>

            <div className="space-y-3 pt-2">
              <p className="text-xs font-mono uppercase tracking-widest text-cream/80">
                Governance · Risk · Compliance
              </p>
              <h2 className="font-display text-2xl sm:text-3xl font-bold text-surface leading-snug">
                Evidence turns into audit-ready trust.
              </h2>
              <p className="text-sm text-surface/75 leading-relaxed max-w-lg">
                Automate control verification across ISO 27001:2022 and India
                DPDP Act 2023, seal decisions inside a Merkle-rooted ledger, and
                review risk posture with human accountability.
              </p>
            </div>
          </div>

          <div className="space-y-3 pt-4 border-t border-surface/10">
            {TRUST_PILLARS.map((pillar) => (
              <div
                key={pillar.title}
                className="flex items-start gap-3 rounded-lg bg-surface/5 border border-surface/10 px-4 py-3"
              >
                <CheckCircle2 className="w-4 h-4 text-cream shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-semibold text-surface">
                    {pillar.title}
                  </p>
                  <p className="text-xs text-surface/65 mt-0.5">
                    {pillar.detail}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="lg:col-span-5 bg-surface p-7 sm:p-10 flex flex-col justify-center">
          <Card tone="surface" padding="none" className="border-0 shadow-none space-y-6">
            <div className="space-y-2">
              <Badge variant="accent">Google Workspace &amp; Accounts</Badge>
              <h1 className="font-display text-2xl font-bold text-obsidian leading-tight">
                Sign in to Workspace
              </h1>
              <p className="text-sm text-obsidian/70 leading-relaxed">
                Sign in with your Google account to open the compliance workspace.
                Only your short-lived AuditPulse session token is kept in{' '}
                <code className="font-mono text-xs bg-cream/70 px-1.5 py-0.5 rounded-sm text-obsidian font-semibold">
                  sessionStorage
                </code>{' '}
                for this browser tab.
              </p>
            </div>

            {error && <AlertBanner tone="error" message={error} />}

            <div className="space-y-3">
              <Button
                type="button"
                variant="primary"
                size="lg"
                fullWidth
                loading={googleLoading}
                onClick={() => void handleGoogleSignIn()}
                leftIcon={
                  <span
                    aria-hidden="true"
                    className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-surface text-xs font-bold text-obsidian"
                  >
                    G
                  </span>
                }
              >
                {googleLoading
                  ? 'Signing in with Google...'
                  : 'Continue with Google'}
              </Button>

              {showGoogleFallbackBtn && (
                <div
                  ref={googleBtnRef}
                  data-testid="google-fallback-container"
                  className="w-full flex justify-center pt-1 overflow-hidden"
                />
              )}
            </div>

            <div className="rounded-lg bg-pearl border border-obsidian/10 p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-deepgreen">
                <ShieldCheck className="w-4 h-4 shrink-0" />
                <span>Server-Verified Session Security</span>
              </div>
              <p className="text-xs text-obsidian/65 leading-relaxed">
                Protected by single-use cryptographic nonces, replay-digest
                validation, and HMAC-SHA256 session tokens verified against
                revocation status on every API call.
              </p>
            </div>
          </Card>
        </section>
      </div>
    </div>
  )
}

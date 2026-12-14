interface GoogleCredentialResponse {
  credential: string
  select_by?: string
}

interface GooglePromptMomentNotification {
  isNotDisplayed?: () => boolean
  isSkippedMoment?: () => boolean
  isDismissedMoment?: () => boolean
  getDismissedReason?: () => string
}

interface GoogleIdConfiguration {
  client_id: string
  nonce?: string
  ux_mode?: 'popup' | 'redirect'
  use_fedcm_for_prompt?: boolean
  callback: (response: GoogleCredentialResponse) => void
}

interface GoogleAccountsId {
  initialize: (config: GoogleIdConfiguration) => void
  prompt: (
    momentListener?: (notification: GooglePromptMomentNotification) => void
  ) => void
  renderButton?: (
    parent: HTMLElement,
    options: Record<string, unknown>
  ) => void
}

interface Window {
  google?: {
    accounts?: {
      id?: GoogleAccountsId
    }
  }
}

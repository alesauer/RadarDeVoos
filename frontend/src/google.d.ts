// Tipos mínimos do Google Identity Services (https://accounts.google.com/gsi/client).
interface GoogleCredentialResponse { credential: string }

interface Window {
  google?: {
    accounts: {
      id: {
        initialize(options: {
          client_id: string
          callback: (r: GoogleCredentialResponse) => void
          auto_select?: boolean
          ux_mode?: 'popup' | 'redirect'
        }): void
        renderButton(el: HTMLElement, options: Record<string, unknown>): void
        disableAutoSelect(): void
      }
    }
  }
}

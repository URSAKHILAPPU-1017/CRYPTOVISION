import { Component, type ErrorInfo, type ReactNode } from 'react'

interface State {
  hasError: boolean
  message: string
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { hasError: false, message: '' }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || 'Unexpected rendering error.' }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('CryptoVision ErrorBoundary:', error, info)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="auth-loading">
          <div className="panel" style={{ padding: 28, maxWidth: 460 }}>
            <span className="eyebrow">APPLICATION RECOVERY</span>
            <h3>Something went wrong</h3>
            <p className="muted-copy">{this.state.message}</p>
            <button type="button" className="button button-small" onClick={() => window.location.reload()}>
              Reload workspace
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

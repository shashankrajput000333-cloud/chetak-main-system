import { Component, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";
import Button from "@/components/ui/Button";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallback?: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
    console.error("ErrorBoundary caught an error:", error, errorInfo);
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }

      return (
        <div className="flex min-h-[400px] items-center justify-center p-6">
          <div className="w-full max-w-md rounded-xl border border-red-500/30 bg-surface-800 p-6 shadow-xl">
            <div className="flex flex-col items-center text-center">
              <div className="mb-4 rounded-full bg-red-500/10 p-3">
                <AlertTriangle className="h-8 w-8 text-red-500" />
              </div>
              <h2 className="mb-2 text-xl font-semibold text-slate-200">
                Something went wrong
              </h2>
              <p className="mb-4 text-sm text-slate-400">
                An unexpected error occurred. Please try again.
              </p>
              {this.state.error && (
                <details className="mb-4 w-full rounded-lg bg-surface-900 p-3 text-left">
                  <summary className="cursor-pointer text-xs font-medium text-slate-400">
                    Error details
                  </summary>
                  <pre className="mt-2 overflow-auto text-xs text-red-400">
                    {this.state.error.message}
                  </pre>
                </details>
              )}
              <Button variant="primary" onClick={this.handleReset}>
                Try Again
              </Button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;

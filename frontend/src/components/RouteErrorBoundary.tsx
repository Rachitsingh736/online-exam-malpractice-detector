import { Component, type ErrorInfo, type ReactNode } from "react";
import { Link } from "react-router-dom";

type Props = {
  children: ReactNode;
  homeTo?: string;
};

type State = { error: Error | null };

export class RouteErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("application_render_error", error.message, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    const homeTo = this.props.homeTo || "/";
    return (
      <div className="card p-6 space-y-3" role="alert">
        <h2 className="text-xl font-semibold">This page could not be displayed</h2>
        <p className="text-sm text-slate-600">
          An unexpected error stopped this screen. Your other navigation is still available. You can retry or return to the dashboard.
        </p>
        <p className="text-sm text-slate-500">{this.state.error.message}</p>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-primary" onClick={() => this.setState({ error: null })}>
            Retry
          </button>
          <Link className="btn-ghost" to={homeTo}>
            Return to dashboard
          </Link>
        </div>
      </div>
    );
  }
}

import { Component, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export default class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: { componentStack: string }) {
    console.error("ErrorBoundary caught:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="h-full flex items-center justify-center bg-[#0f1115]">
          <div className="text-center space-y-4 max-w-md px-6">
            <div className="text-4xl">⚠️</div>
            <h2 className="text-lg font-semibold text-[#f4f6fa]">
              页面遇到错误
            </h2>
            <p className="text-sm text-[#6f7887]">
              请尝试刷新页面。如果问题持续出现，请检查后端服务是否正常运行。
            </p>
            <button
              onClick={() => {
                this.setState({ hasError: false, error: null });
                window.location.reload();
              }}
              className="px-4 py-2 text-sm rounded bg-[#5b8cff] text-white hover:bg-[#4a7ae6] transition-colors"
            >
              刷新页面
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

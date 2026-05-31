import { useEffect, useState, useCallback } from "react";
import { Bot, Cpu, Database, Circle, WifiOff } from "lucide-react";
import { getSystemStatus, getKBStatus } from "../api/client";
import type { SystemStatus, KBStatus } from "../api/types";

function StatusDot({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span className="inline-flex items-center gap-1 text-xs" title={label}>
      <Circle
        size={8}
        fill={ok ? "#35c759" : "#ff453a"}
        stroke={ok ? "#35c759" : "#ff453a"}
      />
      {label}
    </span>
  );
}

function LoadingDot({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-1 text-xs" title={label}>
      <Circle size={8} fill="#6f7887" stroke="#6f7887" />
      {label}
    </span>
  );
}

export default function TopStatusBar() {
  const [sys, setSys] = useState<SystemStatus | null>(null);
  const [kb, setKb] = useState<KBStatus | null>(null);
  const [error, setError] = useState(false);

  const load = useCallback(() => {
    let cancelled = false;
    async function fetch() {
      try {
        const [s, k] = await Promise.all([getSystemStatus(), getKBStatus()]);
        if (!cancelled) {
          setSys(s);
          setKb(k);
          setError(false);
        }
      } catch {
        if (!cancelled) setError(true);
      }
    }
    fetch();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const cleanup = load();
    // Auto-retry every 30s on failure
    const interval = setInterval(() => {
      if (error) load();
    }, 30_000);
    return () => {
      cleanup();
      clearInterval(interval);
    };
  }, [load, error]);

  const loading = !sys && !error;

  return (
    <header className="flex items-center justify-between h-11 px-4 bg-[#171a21] border-b border-[#2a2f3a] shrink-0 select-none">
      <div className="flex items-center gap-3">
        <Bot size={18} className="text-[#5b8cff]" />
        <span className="text-sm font-semibold text-[#f4f6fa]">
          多模态客服智能体工作台
        </span>
      </div>

      <div className="flex items-center gap-4 text-xs text-[#a8b0bd]">
        {loading && (
          <>
            <span className="flex items-center gap-1.5">
              <Cpu size={13} />
              <LoadingDot label="检测中..." />
            </span>
            <span className="flex items-center gap-1.5">
              <Database size={13} />
              <LoadingDot label="检测中..." />
            </span>
            <span className="flex items-center gap-1.5">
              <LoadingDot label="检测中..." />
            </span>
          </>
        )}
        {error && (
          <span className="flex items-center gap-1.5 text-[#ff453a]">
            <WifiOff size={13} />
            API 未连接
          </span>
        )}
        {!loading && !error && (
          <>
            <span className="flex items-center gap-1.5" title={sys?.vl_model_path ?? ""}>
              <Cpu size={13} />
              <StatusDot ok={sys?.vl_model_ready ?? false} label="VL模型" />
            </span>
            <span className="flex items-center gap-1.5">
              <Database size={13} />
              <StatusDot ok={(kb?.chroma_count ?? 0) > 0} label="知识库" />
            </span>
            <span className="flex items-center gap-1.5">
              <StatusDot
                ok={sys?.cuda_available ?? false}
                label={sys?.gpu_name ? `GPU: ${sys.gpu_name}` : "GPU"}
              />
            </span>
          </>
        )}
      </div>
    </header>
  );
}

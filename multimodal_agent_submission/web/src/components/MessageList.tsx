import { User, Bot } from "lucide-react";
import type { ChatMessage } from "../api/types";

interface Props {
  messages: ChatMessage[];
  loading?: boolean;
  loadingHint?: string;
}

function ConfidenceBadge({ confidence }: { confidence?: string }) {
  if (!confidence) return null;
  const isHigh = confidence === "normal";
  return (
    <span
      className={`inline-block ml-2 px-1.5 py-0.5 text-[10px] rounded font-medium
        ${isHigh ? "bg-[#35c759]/15 text-[#35c759]" : "bg-[#ffcc00]/15 text-[#ffcc00]"}`}
    >
      置信度: {isHigh ? "高" : "低"}
    </span>
  );
}

export default function MessageList({ messages, loading, loadingHint }: Props) {
  if (messages.length === 0 && !loading) {
    return (
      <div className="flex-1 flex items-center justify-center text-sm text-[#6f7887]">
        <div className="text-center space-y-2">
          <Bot size={32} className="mx-auto text-[#5b8cff]/50" />
          <p>输入问题，开始多模态客服问答</p>
          <p className="text-xs">支持文本 + 图片，可启用 Qwen2.5-VL 视觉理解</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
      {messages.map((msg) => (
        <div key={msg.id} className="flex gap-3">
          {/* Avatar */}
          <div
            className={`shrink-0 w-7 h-7 rounded-full flex items-center justify-center
              ${msg.role === "user" ? "bg-[#5b8cff]/20" : "bg-[#35c759]/20"}`}
          >
            {msg.role === "user" ? (
              <User size={14} className="text-[#5b8cff]" />
            ) : (
              <Bot size={14} className="text-[#35c759]" />
            )}
          </div>

          {/* Content */}
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-medium text-[#a8b0bd]">
                {msg.role === "user" ? "你" : "智能助手"}
              </span>
              {msg.role === "assistant" && (
                <ConfidenceBadge confidence={msg.confidence} />
              )}
              <span className="text-[10px] text-[#6f7887]">
                {new Date(msg.createdAt).toLocaleTimeString("zh-CN", {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </span>
            </div>

            {/* User image */}
            {msg.imageUrl && (
              <img
                src={msg.imageUrl}
                alt="user upload"
                className="max-h-40 rounded border border-[#2a2f3a] mb-2 object-cover"
              />
            )}

            {/* Text */}
            <div className="text-sm text-[#f4f6fa] leading-relaxed whitespace-pre-wrap break-words">
              {msg.text}
            </div>

            {/* Sources */}
            {msg.sources && msg.sources.length > 0 && (
              <div className="mt-2 pt-2 border-t border-[#2a2f3a]">
                <span className="text-[10px] text-[#6f7887] uppercase tracking-wide">
                  来源
                </span>
                <ul className="mt-1 text-xs text-[#a8b0bd] space-y-0.5">
                  {msg.sources.slice(0, 5).map((s, i) => (
                    <li key={i} className="truncate">
                      {s}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Related images */}
            {msg.relatedImages && msg.relatedImages.length > 0 && (
              <div className="mt-2 flex gap-2 flex-wrap">
                {msg.relatedImages.slice(0, 4).map((img, i) => (
                  <img
                    key={i}
                    src={`/static/kb-images/${img.filename || "unknown"}`}
                    alt={img.reason || `related ${i}`}
                    title={img.reason || img.filename || ""}
                    className="h-20 rounded border border-[#2a2f3a] object-cover"
                    onError={(e) => {
                      (e.target as HTMLImageElement).style.display = "none";
                    }}
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      ))}

      {/* Loading skeleton */}
      {loading && (
        <div className="flex gap-3">
          <div className="shrink-0 w-7 h-7 rounded-full bg-[#35c759]/20 flex items-center justify-center">
            <Bot size={14} className="text-[#35c759]" />
          </div>
          <div className="flex-1 min-w-0 space-y-3">
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium text-[#a8b0bd]">智能助手</span>
              <span className="inline-block w-2 h-2 rounded-full bg-[#5b8cff] animate-pulse" />
              <span className="text-xs text-[#5b8cff]">{loadingHint || "大模型深度推理中..."}</span>
            </div>
            {/* Skeleton blocks */}
            <div className="space-y-2.5">
              <div className="h-3.5 bg-[#1f2430] rounded w-2/3 animate-pulse" />
              <div className="h-3.5 bg-[#1f2430] rounded w-full animate-pulse" />
              <div className="h-3.5 bg-[#1f2430] rounded w-4/5 animate-pulse" />
              <div className="h-3.5 bg-[#1f2430] rounded w-3/4 animate-pulse" />
            </div>
            {/* Source skeleton */}
            <div className="pt-2 border-t border-[#2a2f3a] space-y-1.5">
              <div className="h-2.5 bg-[#1f2430] rounded w-16 animate-pulse" />
              <div className="h-2.5 bg-[#1f2430] rounded w-48 animate-pulse" />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

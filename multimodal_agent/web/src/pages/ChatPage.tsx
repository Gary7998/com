import { useState, useCallback, useRef } from "react";
import ChatComposer from "../components/ChatComposer";
import MessageList from "../components/MessageList";
import EvidencePanel from "../components/EvidencePanel";
import { sendChat } from "../api/client";
import type { ChatMessage, EvidenceItem } from "../api/types";

let _msgId = 0;
function nextId() {
  return `msg-${++_msgId}-${Date.now()}`;
}

export default function ChatPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeEvidence, setActiveEvidence] = useState<ChatMessage | null>(null);
  const [evidenceCollapsed, setEvidenceCollapsed] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loadingHint, setLoadingHint] = useState<string>("");

  const handleSend = useCallback(
    async (text: string, imagePath: string | null, useVL: boolean) => {
      const userMsg: ChatMessage = {
        id: nextId(),
        role: "user",
        text,
        imageUrl: imagePath ? `/static/uploads/${imagePath.split("/").pop() || imagePath.split("\\").pop()}` : undefined,
        createdAt: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, userMsg]);
      setError(null);
      setLoading(true);
      setLoadingHint(useVL ? "大模型深度推理中，预计 25-35 秒..." : "");

      // Progress hints for VL model
      const hintTimers: ReturnType<typeof setTimeout>[] = [];
      if (useVL) {
        hintTimers.push(
          setTimeout(() => setLoadingHint("仍在处理，请耐心等待..."), 25_000)
        );
        hintTimers.push(
          setTimeout(() => setLoadingHint("答案即将生成，感谢等待..."), 50_000)
        );
      }

      // AbortController with 120s timeout
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 120_000);

      try {
        const res = await sendChat(
          {
            query: text,
            image_path: imagePath,
            use_vl_model: useVL,
            session_id: "web-session",
          },
          controller.signal
        );

        const assistantMsg: ChatMessage = {
          id: nextId(),
          role: "assistant",
          text: res.answer,
          createdAt: new Date().toISOString(),
          confidence: res.confidence,
          sources: res.sources,
          evidence: res.selected_evidence as EvidenceItem[],
          relatedImages: res.related_images,
          logPath: res.log_path,
        };

        setMessages((prev) => [...prev, assistantMsg]);
        setActiveEvidence(assistantMsg);
        setEvidenceCollapsed(false);
        setLoadingHint("");
      } catch (err) {
        const isTimeout = err instanceof DOMException && err.name === "AbortError";
        const msg = isTimeout
          ? "请求超时（120 秒），智能体仍在后台处理，请稍后重试"
          : err instanceof Error ? err.message : "未知错误";
        setError(msg);
        const errMsg: ChatMessage = {
          id: nextId(),
          role: "assistant",
          text: `❌ 错误: ${msg}`,
          createdAt: new Date().toISOString(),
          confidence: "low",
        };
        setMessages((prev) => [...prev, errMsg]);
        setLoadingHint("");
      } finally {
        clearTimeout(timeoutId);
        hintTimers.forEach(clearTimeout);
        setLoading(false);
      }
    },
    []
  );

  return (
    <div className="flex-1 flex min-h-0">
      {/* Main chat column */}
      <div className="flex-1 flex flex-col min-w-0">
        <MessageList messages={messages} loading={loading} loadingHint={loadingHint} />
        {error && (
          <div className="px-4 py-2 bg-[#ff453a]/10 border-t border-[#ff453a]/30 text-xs text-[#ff453a]">
            {error}
          </div>
        )}
        <ChatComposer onSend={handleSend} disabled={loading} />
      </div>

      {/* Evidence panel */}
      <EvidencePanel
        message={activeEvidence}
        collapsed={evidenceCollapsed}
        onToggle={() => setEvidenceCollapsed(!evidenceCollapsed)}
      />
    </div>
  );
}

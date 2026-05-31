import { FileSearch, ChevronRight, Image, FileJson } from "lucide-react";
import type { EvidenceItem, ChatMessage } from "../api/types";

interface Props {
  message: ChatMessage | null;
  collapsed: boolean;
  onToggle: () => void;
}

export default function EvidencePanel({ message, collapsed, onToggle }: Props) {
  // When collapsed, show a slim toggle bar
  if (collapsed) {
    return (
      <button
        onClick={onToggle}
        className="shrink-0 w-8 bg-[#171a21] border-l border-[#2a2f3a] flex flex-col items-center pt-3
                   text-[#6f7887] hover:text-[#a8b0bd] transition-colors"
        title="展开证据栏"
      >
        <FileSearch size={16} />
        <span className="text-[9px] mt-1 writing-vertical">证据</span>
      </button>
    );
  }

  const evidence: EvidenceItem[] = message?.evidence ?? [];
  const intent = message?.evidence?.[0]?.metadata
    ? (message as unknown as { intent?: Record<string, unknown> }).intent
    : undefined;

  return (
    <aside className="w-80 shrink-0 bg-[#171a21] border-l border-[#2a2f3a] flex flex-col overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2.5 border-b border-[#2a2f3a]">
        <div className="flex items-center gap-2 text-xs font-medium text-[#a8b0bd]">
          <FileSearch size={14} className="text-[#5b8cff]" />
          检索证据
        </div>
        <button
          onClick={onToggle}
          className="text-[#6f7887] hover:text-[#f4f6fa] transition-colors"
          title="折叠"
        >
          <ChevronRight size={14} />
        </button>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {!message ? (
          <p className="text-xs text-[#6f7887] text-center mt-8">
            发送问题后将在此展示
            <br />
            检索证据和来源信息
          </p>
        ) : evidence.length === 0 ? (
          <p className="text-xs text-[#6f7887] text-center mt-8">
            本次未检索到匹配证据
          </p>
        ) : (
          evidence.map((item, idx) => (
            <EvidenceCard key={item.chunk_id || idx} item={item} index={idx} />
          ))
        )}

        {/* Log link */}
        {message?.logPath && (
          <div className="pt-2 border-t border-[#2a2f3a]">
            <a
              href="#"
              onClick={(e) => {
                e.preventDefault();
              }}
              className="flex items-center gap-1.5 text-[10px] text-[#6f7887] hover:text-[#5b8cff] transition-colors"
            >
              <FileJson size={11} />
              查看完整 JSON 日志
            </a>
          </div>
        )}
      </div>
    </aside>
  );
}

function EvidenceCard({ item, index }: { item: EvidenceItem; index: number }) {
  const meta = item.metadata ?? {};
  const scorePct = Math.round((item.score ?? 0) * 100);

  return (
    <div className="bg-[#1f2430] border border-[#2a2f3a] rounded p-2.5 space-y-1.5 text-xs">
      {/* Header */}
      <div className="flex items-center justify-between">
        <span className="text-[10px] text-[#6f7887]">#{index + 1}</span>
        <span
          className={`text-[10px] font-medium px-1.5 py-0.5 rounded
            ${scorePct >= 70 ? "bg-[#35c759]/15 text-[#35c759]" : "bg-[#ffcc00]/15 text-[#ffcc00]"}`}
        >
          {scorePct}%
        </span>
      </div>

      {/* Fields */}
      <div className="space-y-1">
        <Field label="手册" value={String(meta.manual_id ?? "-")} />
        <Field label="页码" value={meta.page != null ? String(meta.page) : "-"} />
        <Field
          label="标题"
          value={String(meta.title_path ?? "-")}
          mono
        />
        <Field
          label="类型"
          value={String(meta.evidence_type ?? meta.type ?? meta.policy_category ?? "manual_qa")}
        />
      </div>

      {/* Text excerpt */}
      <div className="pt-1.5 border-t border-[#2a2f3a]">
        <p className="text-[11px] text-[#a8b0bd] leading-relaxed line-clamp-4">
          {(item.text ?? "").slice(0, 300)}
        </p>
      </div>

      {/* Linked images */}
      {Array.isArray(meta.linked_images) && (meta.linked_images as string[]).length > 0 && (
        <div className="pt-1.5 border-t border-[#2a2f3a]">
          <span className="flex items-center gap-1 text-[10px] text-[#6f7887] mb-1">
            <Image size={10} />
            相关配图 ({(meta.linked_images as string[]).length})
          </span>
          <div className="flex gap-1 flex-wrap">
            {(meta.linked_images as string[]).slice(0, 3).map((img, i) => (
              <span
                key={i}
                className="text-[9px] px-1.5 py-0.5 bg-[#171a21] rounded text-[#a8b0bd] truncate max-w-[120px]"
                title={img}
              >
                {img.split("/").pop() || img.split("\\").pop() || img}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function Field({
  label,
  value,
  mono,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="flex gap-1.5">
      <span className="text-[10px] text-[#6f7887] shrink-0">{label}:</span>
      <span
        className={`text-[11px] text-[#a8b0bd] truncate ${mono ? "font-mono" : ""}`}
        title={value}
      >
        {value}
      </span>
    </div>
  );
}

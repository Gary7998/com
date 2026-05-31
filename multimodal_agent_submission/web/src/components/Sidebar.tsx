import { MessageSquare, FileText, Database, ScrollText, Settings } from "lucide-react";

const NAV_ITEMS = [
  { id: "chat", label: "智能问答", icon: MessageSquare, active: true },
  { id: "batch", label: "批量评测", icon: FileText, active: false },
  { id: "kb", label: "知识库管理", icon: Database, active: false },
  { id: "logs", label: "运行日志", icon: ScrollText, active: false },
  { id: "settings", label: "系统设置", icon: Settings, active: false },
];

export default function Sidebar() {
  return (
    <aside className="w-52 shrink-0 bg-[#171a21] border-r border-[#2a2f3a] flex flex-col select-none">
      <nav className="flex-1 pt-3">
        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            disabled={!item.active}
            className={`w-full flex items-center gap-2.5 px-4 py-2.5 text-sm transition-colors
              ${item.active
                ? "text-[#f4f6fa] bg-[#1f2430] border-l-2 border-[#5b8cff]"
                : "text-[#6f7887] cursor-not-allowed"
              }`}
          >
            <item.icon size={16} />
            {item.label}
          </button>
        ))}
      </nav>

      {/* Footer hint */}
      <div className="px-4 py-3 border-t border-[#2a2f3a] text-[10px] text-[#6f7887]">
        MVP v0.1 · 智能问答
      </div>
    </aside>
  );
}

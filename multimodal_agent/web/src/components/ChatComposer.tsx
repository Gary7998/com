import { useState, useRef, type FormEvent } from "react";
import { Send, Paperclip, Eye, EyeOff, X } from "lucide-react";
import { uploadImage } from "../api/client";

interface Props {
  onSend: (text: string, imagePath: string | null, useVL: boolean) => void;
  disabled?: boolean;
}

export default function ChatComposer({ onSend, disabled }: Props) {
  const [text, setText] = useState("");
  const [useVL, setUseVL] = useState(true);
  const [uploadedPath, setUploadedPath] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  async function handleUpload(file: File) {
    setUploading(true);
    try {
      const res = await uploadImage(file);
      setUploadedPath(res.image_path);
      setPreviewUrl(res.preview_url);
    } catch (err) {
      console.error("Upload failed", err);
    } finally {
      setUploading(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) return;
    onSend(trimmed, uploadedPath, useVL);
    setText("");
    setUploadedPath(null);
    setPreviewUrl(null);
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="border-t border-[#2a2f3a] bg-[#171a21] p-3 space-y-2"
    >
      {/* Image preview */}
      {previewUrl && (
        <div className="relative inline-block">
          <img
            src={previewUrl}
            alt="upload"
            className="h-16 rounded border border-[#2a2f3a] object-cover"
          />
          <button
            type="button"
            onClick={() => {
              setUploadedPath(null);
              setPreviewUrl(null);
            }}
            className="absolute -top-1.5 -right-1.5 bg-[#1f2430] rounded-full p-0.5 text-[#ff453a]"
          >
            <X size={12} />
          </button>
        </div>
      )}

      {/* Text input */}
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            handleSubmit(e);
          }
        }}
        placeholder="输入客服问题，例如：人体工学椅扶手变松怎么办？"
        rows={2}
        disabled={disabled}
        className="w-full bg-[#1f2430] border border-[#2a2f3a] rounded px-3 py-2 text-sm
                   text-[#f4f6fa] placeholder-[#6f7887] resize-none
                   focus:outline-none focus:border-[#5b8cff] disabled:opacity-50"
      />

      {/* Toolbar */}
      <div className="flex items-center gap-2">
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) handleUpload(file);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          disabled={disabled || uploading}
          className="flex items-center gap-1 px-2.5 py-1.5 text-xs rounded
                     bg-[#1f2430] border border-[#2a2f3a] text-[#a8b0bd]
                     hover:border-[#5b8cff] hover:text-[#f4f6fa]
                     disabled:opacity-50 transition-colors"
        >
          <Paperclip size={13} />
          {uploading ? "上传中…" : "上传图片"}
        </button>

        <button
          type="button"
          onClick={() => setUseVL(!useVL)}
          className={`flex items-center gap-1 px-2.5 py-1.5 text-xs rounded border transition-colors
            ${useVL
              ? "bg-[#5b8cff]/10 border-[#5b8cff] text-[#5b8cff]"
              : "bg-[#1f2430] border-[#2a2f3a] text-[#a8b0bd]"
            }`}
        >
          {useVL ? <Eye size={13} /> : <EyeOff size={13} />}
          {useVL ? "VL 已启用" : "VL 已关闭"}
        </button>

        <div className="flex-1" />

        <button
          type="submit"
          disabled={disabled || !text.trim()}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded
                     bg-[#5b8cff] text-white font-medium
                     hover:bg-[#4a7ae6] disabled:opacity-40 transition-colors"
        >
          <Send size={13} />
          发送
        </button>
      </div>
    </form>
  );
}

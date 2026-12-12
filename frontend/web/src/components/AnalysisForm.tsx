import { useLayoutEffect, useRef, useState, type ClipboardEvent, type DragEvent, type Ref } from "react";
import type { Sample } from "../lib/fixtures";
import type { Draft, ScreenConfig } from "../lib/screens";
import I, { type IconType } from "./icons";
import FilePreview from "./FilePreview";
import SamplePopover from "./SamplePopover";
import Segmented from "./ui/Segmented";
import UrlPreview from "./UrlPreview";

interface Props {
  config: ScreenConfig;
  draft: Draft;
  active: boolean;
  busy: boolean;
  loadingSample: boolean;
  canSubmit: boolean;
  fieldError: string | null;
  samples: Sample[];
  formRef: Ref<HTMLDivElement>;
  submitRef: Ref<HTMLButtonElement>;
  onText: (v: string) => void;
  onUrl: (v: string) => void;
  onLinkMode: (m: Draft["linkMode"]) => void;
  onJobMode: (m: "content" | "url") => void;
  onFile: (f: File) => void;
  onRemoveFile: () => void;
  onViewImage: () => void;
  onClear: () => void;
  onSubmit: () => void;
  onCancel: () => void;
  onPickSample: (s: Sample, failOnce: boolean) => void;
}

export default function AnalysisForm(p: Props) {
  const { config, draft, busy } = p;
  const fileInput = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);
  const textInput = useRef<HTMLTextAreaElement>(null);
  const dragDepth = useRef(0);
  const [dragging, setDragging] = useState(false);

  const media = config.kind === "media";
  const jobUrl = config.id === "job" && draft.jobMode === "url";
  useLayoutEffect(() => {
    const field = textInput.current;
    if (!field || !p.active) return;
    const resize = () => {
      field.style.height = "auto";
      field.style.height = `${Math.min(field.scrollHeight, 440)}px`;
    };
    resize();
    let width = field.clientWidth;
    const observer = new ResizeObserver(() => {
      if (field.clientWidth !== width) {
        width = field.clientWidth;
        resize();
      }
    });
    observer.observe(field);
    return () => observer.disconnect();
  }, [draft.text, p.active, jobUrl]);
  const accept = media
    ? ".wav,.mp3,audio/wav,audio/mpeg"
    : ".png,.jpg,.jpeg,image/png,image/jpeg";
  const isEmpty = !draft.text && !draft.url && !draft.file;
  const ids = { field: `${config.id}-field`, error: `${config.id}-field-error` };
  const openPicker = () => fileInput.current?.click();

  const takeFile = (f: File | undefined) => {
    if (!f) return;
    if (jobUrl) p.onJobMode("content");
    if (config.kind === "link" && draft.linkMode === "url") p.onLinkMode("qr");
    p.onFile(f);
  };

  const hasFiles = (e: DragEvent) => e.dataTransfer.types.includes("Files");
  const dnd = {
    onDragEnter: (e: DragEvent) => {
      if (!hasFiles(e) || busy) return;
      e.preventDefault();
      dragDepth.current += 1;
      setDragging(true);
    },
    onDragOver: (e: DragEvent) => {
      if (hasFiles(e) && !busy) e.preventDefault();
    },
    onDragLeave: () => {
      dragDepth.current = Math.max(0, dragDepth.current - 1);
      if (dragDepth.current === 0) setDragging(false);
    },
    onDrop: (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      dragDepth.current = 0;
      setDragging(false);
      if (!busy) takeFile(e.dataTransfer.files[0]);
    },
  };

  // Images are only taken when the user actively pastes one.
  const onPaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const img = Array.from(e.clipboardData.files).find((f) => f.type.startsWith("image/"));
    if (!img) return;
    if (!e.clipboardData.getData("text")) e.preventDefault();
    takeFile(img);
  };

  const errorProps = p.fieldError ? { "aria-invalid": true, "aria-describedby": ids.error } : {};

  const dropzone = (title: string, caption: string, Icon: IconType) => (
    <button
      type="button"
      data-primary
      onClick={openPicker}
      disabled={busy}
      {...errorProps}
      className="flex w-full flex-col items-center justify-center gap-1 rounded-[14px] border border-dashed border-[#c4c7c5] px-6 py-12 text-center transition-colors hover:bg-canvas disabled:opacity-60"
    >
      <span className="mb-2 grid size-12 place-items-center rounded-full bg-hover text-subtle">
        <Icon className="size-6" />
      </span>
      <span className="text-[16px] font-medium text-ink">{title}</span>
      <span className="text-[14px] text-muted">{caption}</span>
    </button>
  );

  const filePreview = (kind: "image" | "media") =>
    draft.file && (
      <FilePreview
        kind={kind}
        selected={draft.file}
        busy={busy}
        active={p.active}
        onRemove={p.onRemoveFile}
        onView={p.onViewImage}
      />
    );

  let body;
  if (jobUrl) {
    body = (
      <div className="well flex min-h-14 items-center gap-3 rounded-[14px] px-4">
        <label htmlFor={ids.field} className="sr-only">Link bài tuyển dụng</label>
        <I.Link className="size-5 shrink-0 text-muted" />
        <input id={ids.field} data-primary type="url" inputMode="url" value={draft.url}
          placeholder="https://…" readOnly={busy} autoComplete="off" spellCheck={false}
          {...errorProps} onChange={e => p.onUrl(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter") p.onSubmit(); }}
          className="min-w-0 flex-1 bg-transparent py-3 text-[17px] text-ink" />
      </div>
    );
  } else if (config.kind === "textImage") {
    body = (
      <div className="rounded-[16px]">
        <textarea
          ref={textInput}
          id={ids.field}
          aria-label={config.fieldLabel}
          data-primary
          rows={2}
          maxLength={10000}
          value={draft.text}
          readOnly={busy}
          placeholder={config.placeholder}
          onChange={(e) => p.onText(e.target.value)}
          onPaste={onPaste}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) p.onSubmit();
          }}
          className="composer-textarea block w-full resize-none bg-transparent px-3 py-3 text-[17px] leading-relaxed text-ink outline-none placeholder:text-[#80868b]"
        />
        {draft.file && (
          <div className="mx-2 mb-1 rounded-[14px] bg-canvas p-2.5">{filePreview("image")}</div>
        )}
      </div>
    );
  } else if (config.kind === "link") {
    body =
      draft.linkMode === "url" ? (
        <div className="well flex h-14 items-center gap-3 rounded-[14px] px-4">
          <label htmlFor={ids.field} className="sr-only">
            {config.fieldLabel}
          </label>
          <I.Globe className="size-5 shrink-0 text-muted" />
          <input
            id={ids.field}
            data-primary
            type="url"
            inputMode="url"
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            placeholder="https://…"
            value={draft.url}
            readOnly={busy}
            {...errorProps}
            onChange={(e) => p.onUrl(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                p.onSubmit();
              }
            }}
            className="h-full min-w-0 flex-1 bg-transparent text-[17px] text-ink placeholder:text-[#80868b]"
          />
        </div>
      ) : draft.file ? (
        <div className="rounded-[14px] bg-canvas p-2.5">{filePreview("image")}</div>
      ) : (
        dropzone("Chọn ảnh QR", "PNG, JPG · tối đa 10 MB", I.Qrcode)
      );
  } else {
    body = draft.file ? (
      <div className="rounded-[14px] bg-canvas p-2.5">{filePreview("media")}</div>
    ) : (
      dropzone("Chọn bản ghi giọng nói", "WAV, MP3 · 2–60 giây · tối đa 10 MB", I.Waveform)
    );
  }

  return (
    <>
      <div
        ref={p.formRef}
        {...dnd}
        className="composer card relative p-2 sm:p-3"
      >
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 pt-1 pl-3">
          {config.id === "job" ? (
            <Segmented label="Cách nhập tin tuyển dụng" value={draft.jobMode ?? "content"}
              onChange={p.onJobMode} disabled={busy}
              options={[
                { value: "content", label: "Dán nội dung" },
                { value: "url", label: "Dán link", icon: I.Link },
              ]} />
          ) : config.kind === "link" ? (
            <Segmented
              label="Cách nhập"
              value={draft.linkMode}
              onChange={p.onLinkMode}
              disabled={busy}
              options={[
                { value: "url", label: "Liên kết", icon: I.Link },
                { value: "qr", label: "Ảnh QR", icon: I.Qrcode },
              ]}
            />
          ) : config.kind === "textImage" ? (
            <label htmlFor={ids.field} className="text-[16px] font-medium text-subtle">
              {config.fieldLabel}
            </label>
          ) : (
            <p className="text-[16px] font-medium text-subtle">{config.fieldLabel}</p>
          )}
          <SamplePopover
            samples={p.samples}
            disabled={busy || p.loadingSample}
            onPick={p.onPickSample}
          />
        </div>

        {body}
        {(jobUrl || (config.kind === "link" && draft.linkMode === "url")) && <UrlPreview value={draft.url} />}

        {p.fieldError && (
          <p
            id={ids.error}
            role="alert"
            className="mt-3 flex items-center gap-2 rounded-2xl bg-danger-bg px-4 py-3 text-[15px] font-medium text-danger-ink"
          >
            <I.ExclamationmarkTriangleFill className="size-4 shrink-0" />
            {p.fieldError}
          </p>
        )}

        <div className="mt-2 flex flex-col gap-3 px-1 pb-0.5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-h-10 flex-wrap items-center gap-x-3 gap-y-1">
            {config.kind === "textImage" && !jobUrl && (
              <>
                <button
                  type="button"
                  onClick={openPicker}
                  disabled={busy}
                  className="btn btn-glass"
                >
                  <I.Paperclip className="size-4" />
                  {draft.file ? "Đổi ảnh" : "Thêm ảnh"}
                </button>
                <span className="text-[14px] text-muted">PNG, JPG · tối đa 10 MB</span>
              </>
            )}
            {config.kind !== "textImage" && draft.file && (
              <button type="button" onClick={openPicker} disabled={busy} className="btn btn-glass">
                Chọn tệp khác
              </button>
            )}
            {config.kind === "link" && draft.linkMode === "qr" && (
              <button
                type="button"
                onClick={() => {
                  p.onLinkMode("qr");
                  cameraInput.current?.click();
                }}
                disabled={busy}
                className="btn btn-glass"
              >
                <I.PhotoFill className="size-4" />
                Quét QR bằng camera
              </button>
            )}
          </div>
          <div className="flex items-center gap-2">
            {busy ? (
              <button
                type="button"
                onClick={p.onCancel}
                className="btn btn-glass h-10 flex-1 px-5 sm:flex-none"
              >
                Hủy
              </button>
            ) : (
              <button
                type="button"
                onClick={p.onClear}
                disabled={isEmpty}
                className="btn btn-glass h-10 flex-1 px-5 sm:flex-none"
              >
                Xóa
              </button>
            )}
            <button
              ref={p.submitRef}
              type="button"
              onClick={p.onSubmit}
              disabled={!p.canSubmit || busy}
              className="btn btn-primary h-11 flex-[2] text-[16px] sm:min-w-[144px] sm:flex-none"
            >
              {busy ? (
                <>
                  <span className="size-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                  Đang kiểm tra…
                </>
              ) : (
                <>
                  Kiểm tra
                  <I.ArrowRight className="size-4" />
                </>
              )}
            </button>
          </div>
        </div>

        {config.kind === "textImage" && (
          <details className="privacy-note">
            <summary>Quyền riêng tư</summary>
            <p>{jobUrl ? "URL bài đăng có thể được gửi đến Google Gemini khi trang công khai không tải được."
              : "Nội dung và ảnh có thể được gửi đến Google Gemini. Hãy che thông tin riêng tư trước."}</p>
          </details>
        )}

        {config.kind === "link" && draft.linkMode === "qr" && (
          <p className="px-2 pt-2 text-[12.5px] text-muted">
            Chụp rõ toàn bộ QR rồi bấm Kiểm tra. QR được giải mã local, không dùng Gemini OCR. Trên máy tính, nút camera có thể mở trình chọn ảnh; liên kết trong QR không được tự mở.
          </p>
        )}

        <input
          ref={fileInput}
          type="file"
          accept={accept}
          hidden
          onChange={(e) => {
            takeFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />

        {config.kind === "link" && draft.linkMode === "qr" && (
          <input
            ref={cameraInput}
            type="file"
            accept="image/png,image/jpeg"
            capture="environment"
            hidden
            onChange={(e) => {
              takeFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        )}

        {dragging && (
          <div className="pointer-events-none absolute inset-1 grid place-items-center rounded-[18px] border border-dashed border-navy/40 bg-white/95">
            <p className="text-[17px] font-medium text-navy">
              {media ? "Thả tệp vào đây" : "Thả ảnh vào đây"}
            </p>
          </div>
        )}
      </div>
    </>
  );
}

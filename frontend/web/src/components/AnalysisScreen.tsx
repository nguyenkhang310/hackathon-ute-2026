import AgentSuggestion from "./AgentSuggestion";
import { useCallback, useEffect, useRef, useState } from "react";
import { analysisClient } from "../lib/analysisClient";
import { useApp } from "../lib/app";
import {
  MAX_AUDIO_SECONDS,
  canDecodeImage,
  isVideo,
  makeSampleWav,
  readMediaDuration,
  validateImage,
  validateMedia,
  type SelectedFile,
} from "../lib/files";
import { SAMPLES, type Sample } from "../lib/fixtures";
import { RISK } from "../lib/labels";
import { EMPTY_DRAFT, type Draft, type ScreenConfig } from "../lib/screens";
import { useStore } from "../lib/store";
import { AnalysisError, type AnalyzeRequest, type AnalyzeResponse } from "../lib/types";
import AnalysisForm from "./AnalysisForm";
import I from "./icons";
import ResultCard from "./ResultCard";

type Phase = "idle" | "loading" | "result" | "error";

const prefersReducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function historyTitle(req: AnalyzeRequest) {
  if (req.input_type === "job" && req.url) return new URL(req.url).hostname;
  if (req.url) return req.url.replace(/^https?:\/\//, "").replace(/\/$/, "");
  if (req.text) return req.text.length > 110 ? `${req.text.slice(0, 110)}…` : req.text;
  return req.file?.name ?? "Nội dung";
}

export default function AnalysisScreen({
  config,
  active,
}: {
  config: ScreenConfig;
  active: boolean;
}) {
  const { toast, copy, viewImage } = useApp();
  const { addHistory, settings } = useStore();
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [phase, setPhase] = useState<Phase>("idle");
  const [result, setResult] = useState<{
    response: AnalyzeResponse;
    file: SelectedFile | null;
    audioContentRequested: boolean;
  } | null>(null);
  const [failure, setFailure] = useState("Chưa thể kiểm tra lúc này.");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [announce, setAnnounce] = useState("");
  const [loadingSample, setLoadingSample] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const formRef = useRef<HTMLDivElement>(null);
  const submitRef = useRef<HTMLButtonElement>(null);
  const resultRef = useRef<HTMLElement>(null);
  const errorRef = useRef<HTMLDivElement>(null);
  const liveUrls = useRef(new Set<string>());

  const samples = SAMPLES.filter((s) => s.screen === config.id && config.id !== "voice");
  const busy = phase === "loading";
  const jobUrl = config.id === "job" && draft.jobMode === "url";

  // Revoke object URLs no longer shown by the form or the result.
  useEffect(() => {
    const keep = new Set([draft.file?.url, result?.file?.url]);
    for (const u of liveUrls.current) {
      if (!keep.has(u)) {
        URL.revokeObjectURL(u);
        liveUrls.current.delete(u);
      }
    }
  }, [draft.file, result]);

  useEffect(() => {
    const urls = liveUrls.current;
    return () => {
      abortRef.current?.abort();
      urls.forEach((u) => URL.revokeObjectURL(u));
    };
  }, []);

  useEffect(() => {
    const behavior = prefersReducedMotion() ? "auto" : "smooth";
    if (phase === "result" && resultRef.current) {
      resultRef.current.scrollIntoView({ behavior, block: "start" });
      resultRef.current.focus({ preventScroll: true });
    }
    if (phase === "error") errorRef.current?.scrollIntoView({ behavior, block: "nearest" });
  }, [phase]);

  const makeSelected = (file: File, duration?: number | null): SelectedFile => {
    const url = URL.createObjectURL(file);
    liveUrls.current.add(url);
    return { file, url, duration };
  };

  const focusPrimary = () => formRef.current?.querySelector<HTMLElement>("[data-primary]")?.focus();

  const canSubmit =
    jobUrl ? !!draft.url.trim() : config.kind === "textImage"
      ? !!draft.text.trim() || !!draft.file
      : config.kind === "link"
        ? draft.linkMode === "url"
          ? !!draft.url.trim()
          : !!draft.file
        : !!draft.file;

  const handleFile = async (file: File) => {
    const media = config.kind === "media";
    const err = media ? validateMedia(file) : validateImage(file);
    if (err) {
      setFieldError(err);
      return;
    }
    const url = URL.createObjectURL(file);
    if (media) {
      const duration = await readMediaDuration(url, isVideo(file));
      if (duration !== null && (duration < 2 || duration > MAX_AUDIO_SECONDS)) {
        URL.revokeObjectURL(url);
        setFieldError("Chọn bản ghi từ 2 đến 60 giây.");
        return;
      }
      liveUrls.current.add(url);
      setDraft((d) => ({ ...d, file: { file, url, duration }, fixtureId: null, audioExternalAi: false }));
    } else {
      if (!(await canDecodeImage(url))) {
        URL.revokeObjectURL(url);
        setFieldError("Ảnh chưa rõ. Thử ảnh khác hoặc dán nội dung.");
        return;
      }
      liveUrls.current.add(url);
      setDraft((d) => ({ ...d, file: { file, url }, fixtureId: null }));
    }
    setFieldError(null);
    setAnnounce(`Đã chọn tệp ${file.name}.`);
  };

  const buildRequest = (): AnalyzeRequest | null => {
    const common = {
      source: "web" as const,
      language: "vi" as const,
      module_hint:
        config.id === "job"
          ? ("job_scam" as const)
          : config.id === "link"
            ? ("phishing" as const)
            : config.id === "voice"
              ? ("voice_scam" as const)
            : undefined,
      fixtureId: draft.fixtureId,
      simulateFailure: draft.failOnce,
    };
    if (jobUrl) {
      try {
        const pasted = draft.url.trim();
        if (!/^https:\/\/\S+$/i.test(pasted)) throw new Error("invalid");
        const url = new URL(pasted);
        if (url.protocol !== "https:" || !url.hostname.includes(".") || url.username || url.password)
          throw new Error("invalid");
        return { ...common, input_type: "job", url: url.href };
      } catch {
        setFieldError("Dán một URL HTTPS dẫn thẳng tới bài tuyển dụng.");
        return null;
      }
    }
    if (config.kind === "textImage") {
      const text = draft.text.trim();
      if (draft.file)
        return { ...common, input_type: "image", file: draft.file.file, text: text || undefined };
      return { ...common, input_type: config.textInputType ?? "text", text };
    }
    if (config.kind === "link") {
      if (draft.linkMode === "qr")
        return draft.file ? { ...common, input_type: "qr", file: draft.file.file } : null;
      const raw = draft.url.trim();
      const withScheme = /^[a-z][a-z\d+.-]*:\/\//i.test(raw) ? raw : `https://${raw}`;
      try {
        const u = new URL(withScheme);
        if (!/^https?:$/.test(u.protocol) || !u.hostname.includes(".")) throw new Error("invalid");
        return { ...common, input_type: "url", url: u.href };
      } catch {
        setFieldError("Liên kết chưa hợp lệ. Kiểm tra lại địa chỉ.");
        return null;
      }
    }
    if (!draft.file) return null;
    return {
      ...common,
      input_type: "audio",
      audio_processing: draft.audioExternalAi ? "external_ai" : "local_only",
      file: draft.file.file,
    };
  };

  const submit = async () => {
    if (!canSubmit || busy) return;
    const req = buildRequest();
    if (!req) return;
    const fileSnapshot = draft.file;
    if (draft.failOnce) setDraft((d) => ({ ...d, failOnce: false }));
    setFieldError(null);
    setResult(null);
    setPhase("loading");
    setAnnounce("Đang kiểm tra…");

    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const response = await analysisClient.analyze(req, ctrl.signal);
      setResult({ response, file: fileSnapshot, audioContentRequested: req.audio_processing === "external_ai" });
      setPhase("result");
      setAnnounce(config.id === "voice" ? "Đã kiểm tra bản ghi." : `Đã có kết quả: ${RISK[response.risk_level].label}.`);
      if (settings.saveHistory)
        addHistory({ screen: config.id, title: historyTitle(req), response });
    } catch (e) {
      if (e instanceof AnalysisError && e.kind === "aborted") {
        setPhase("idle");
        setAnnounce("Đã hủy kiểm tra.");
      } else {
        const messages: Record<string, string> = {
          timeout: "Phân tích quá thời gian. Bạn có thể thử lại.",
          unsupported:
            "Backend chưa hỗ trợ loại nội dung này. Kiểm tra định dạng tệp hoặc module đang kết nối.",
          validation: "Nội dung hoặc tệp chưa hợp lệ. Kiểm tra định dạng và giới hạn rồi thử lại.",
          rate_limited: "Đang có nhiều yêu cầu. Vui lòng chờ một chút rồi thử lại.",
          network: "Không kết nối được máy chủ phân tích. Kiểm tra backend rồi thử lại.",
          server: "Máy chủ chưa trả được kết quả hợp lệ. Vui lòng thử lại.",
        };
        setFailure(
          e instanceof AnalysisError
            ? (messages[e.kind] ?? "Chưa thể kiểm tra lúc này.")
            : "Chưa thể kiểm tra lúc này.",
        );
        setPhase("error");
      }
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null;
    }
  };

  const clear = () => {
    abortRef.current?.abort();
    setDraft(EMPTY_DRAFT);
    setResult(null);
    setPhase("idle");
    setFieldError(null);
    setAnnounce("Đã xóa nội dung.");
    focusPrimary();
  };

  const startOver = () => {
    clear();
    window.scrollTo({ top: 0, behavior: prefersReducedMotion() ? "auto" : "smooth" });
  };

  const editAgain = () => {
    formRef.current?.scrollIntoView({
      behavior: prefersReducedMotion() ? "auto" : "smooth",
      block: "center",
    });
    focusPrimary();
  };

  const pickSample = useCallback(
    async (s: Sample, failOnce: boolean) => {
      setLoadingSample(true);
      try {
        let selected: SelectedFile | null = null;
        if (s.file?.kind === "wav") {
          selected = makeSelected(makeSampleWav(s.file.seconds, s.file.name), s.file.seconds);
        } else if (s.file) {
          const res = await fetch(`${import.meta.env.BASE_URL}${s.file.path}`);
          if (!res.ok) throw new Error("sample");
          const blob = await res.blob();
          selected = makeSelected(new File([blob], s.file.name, { type: s.file.type }));
        }
        abortRef.current?.abort();
        setDraft({
          text: s.text ?? "",
          url: s.url ?? "",
          linkMode: s.linkMode ?? "url",
          jobMode: config.id === "job" && s.url && !selected ? "url" : "content",
          file: selected,
          fixtureId: s.id,
          failOnce,
        });
        setResult(null);
        setPhase("idle");
        setFieldError(null);
        setAnnounce("Đã điền ví dụ. Bấm Kiểm tra.");
        setTimeout(() => submitRef.current?.focus(), 0);
      } catch {
        toast("Chưa tải được ví dụ");
      } finally {
        setLoadingSample(false);
      }
    },
    [config.id, toast],
  );

  return (
    <section hidden={!active} aria-label={config.nav} className="w-full min-w-0">
      {config.id === "voice" && (
        <div className="voice-intro mb-5 flex items-start gap-3 px-1">
          <span className="grid size-11 shrink-0 place-items-center rounded-[14px] bg-navy text-white">
            <I.Waveform className="size-6" />
          </span>
          <div>
            <h2 className="text-[23px] font-semibold tracking-tight text-navy">DeepVoice</h2>
          </div>
        </div>
      )}
      <AnalysisForm
        config={config}
        draft={draft}
        active={active}
        busy={busy}
        loadingSample={loadingSample}
        canSubmit={canSubmit}
        fieldError={fieldError}
        samples={samples}
        formRef={formRef}
        submitRef={submitRef}
        onText={(text) => setDraft((d) => ({ ...d, text, fixtureId: null }))}
        onUrl={(url) => {
          setDraft((d) => ({ ...d, url, fixtureId: null }));
          if (fieldError) setFieldError(null);
        }}
        onLinkMode={(linkMode) => {
          setDraft((d) => ({ ...d, linkMode }));
          setFieldError(null);
        }}
        onJobMode={(jobMode) => {
          const pasted = draft.text.trim();
          const moveUrl = jobMode === "url" && !draft.url && /^https:\/\/\S+$/i.test(pasted);
          setDraft(d => ({ ...d, jobMode, fixtureId: null, ...(moveUrl ? { url: pasted, text: "" } : {}) }));
          setFieldError(null);
          setResult(null);
          setPhase("idle");
        }}
        onFile={handleFile}
        onAudioExternalAi={(audioExternalAi) => setDraft((d) => ({ ...d, audioExternalAi }))}
        onRemoveFile={() => {
          setDraft((d) => ({ ...d, file: null, fixtureId: null, audioExternalAi: false }));
          setFieldError(null);
          setAnnounce("Đã xóa tệp.");
        }}
        onViewImage={() => draft.file && viewImage(draft.file)}
        onClear={clear}
        onSubmit={submit}
        onCancel={() => abortRef.current?.abort()}
        onPickSample={pickSample}
      />

      <div aria-live="polite" className="sr-only">
        {announce}
      </div>

      {phase === "error" && (
        <div
          ref={errorRef}
          role="alert"
          className="card rise-in mt-5 flex flex-col gap-4 p-5 sm:flex-row sm:items-center"
        >
          <span className="grid size-12 shrink-0 place-items-center rounded-full bg-quiet-bg text-ink">
            <I.WifiSlash className="size-5" />
          </span>
          <div className="flex-1">
            <p className="text-[18px] font-medium text-navy">{failure}</p>
            <p className="text-[15px] text-muted">Nội dung vẫn được giữ nguyên.</p>
          </div>
          <button type="button" onClick={submit} className="btn btn-glass h-10 px-5">
            <I.ArrowCounterclockwise className="size-4" />
            Thử lại
          </button>
        </div>
      )}

      {phase === "result" && result && (
        <ResultCard
          ref={resultRef}
          response={result.response}
          screen={config}
          file={result.file}
          audioContentRequested={result.audioContentRequested}
          onReset={startOver}
          onEdit={editAgain}
          onPasteJobContent={() => {
            setDraft(d => ({ ...d, jobMode: "content" }));
            setResult(null);
            setPhase("idle");
            setFieldError(null);
            requestAnimationFrame(editAgain);
          }}
          onCopy={copy}
          onViewImage={viewImage}
        />
      )}
      {phase === "result" && result && config.id !== "voice" && <AgentSuggestion response={result.response} />}
    </section>
  );
}

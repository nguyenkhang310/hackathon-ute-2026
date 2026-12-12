import { scamCatalog, type RuleFinding } from "../lib/scamExplanation";
import type { scamExplanation } from "../lib/scamExplanation";

function Finding({ finding, index }: { finding: RuleFinding; index: number }) {
  const { reference } = finding;
  return (
    <article className="rounded-[14px] border border-line bg-white p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-[17px] font-medium text-ink">
          {index + 1}. {reference.title_vi}
        </h4>
        <span className="rounded-full bg-hover px-2.5 py-1 text-[13px] text-muted">
          {finding.ruleMatched
            ? finding.modelObserved
              ? "Quy tắc + AI"
              : "Quy tắc"
            : "AI đề xuất"}
        </span>
      </div>
      <blockquote className="mt-3 border-l-2 border-amber bg-[#fffaf0] px-3 py-2.5 text-[16px] leading-relaxed break-words text-ink">
        “{finding.quotes[0]}”
      </blockquote>
      <p className="mt-3 text-[16px] leading-relaxed text-subtle">{reference.why_vi}</p>
      <p className="mt-2 text-[14px] text-muted">{reference.unverified_vi}</p>
      <details className="mt-3 border-t border-line pt-1">
        <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-2 text-[14px] font-medium text-safe-ink">
          Quy tắc & nguồn đối chiếu{" "}
          <span aria-hidden className="text-[18px] text-muted">
            ＋
          </span>
        </summary>
        <div className="space-y-3 pt-1 pb-2 text-[14px] leading-relaxed text-subtle">
          <p>
            <span className="font-medium">Điều kiện quy tắc:</span> {reference.condition_vi}
          </p>
          <p>
            <span className="font-medium">Chưa đủ để kết luận:</span>{" "}
            {reference.insufficient_alone_vi}
          </p>
          <p>
            {finding.ruleMatched
              ? "Có tín hiệu từ quy tắc xác định trên nội dung."
              : "AI nhận thấy dấu hiệu; chưa khớp đầy đủ điều kiện quy tắc xác định."}{" "}
            Dẫn chứng đã được kiểm tra khớp nội dung; chưa xác minh người gửi.
          </p>
          {finding.quotes.slice(1, 3).map((quote) => (
            <blockquote key={quote} className="border-l-2 border-line pl-3 break-words">
              “{quote}”
            </blockquote>
          ))}
          <ul className="space-y-2">
            {finding.sources.map((source) => (
              <li key={source.url}>
                <a
                  href={source.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  referrerPolicy="no-referrer"
                  className="inline-flex min-h-11 items-center text-safe-ink underline decoration-safe-ink/30 underline-offset-4 hover:decoration-safe-ink"
                >
                  {source.title}
                </a>
                <p className="text-muted">
                  {source.publisher} · {source.locator} · kiểm tra nguồn {source.checked_at}
                </p>
              </li>
            ))}
          </ul>
          <p className="text-[13px] text-muted">
            {finding.code} · {scamCatalog.version}
          </p>
        </div>
      </details>
    </article>
  );
}

export default function ScamExplanation({
  explanation,
}: {
  explanation: ReturnType<typeof scamExplanation>;
}) {
  const { findings, scenarios } = explanation;
  return (
    <div className="mt-6">
      <h3 className="eyebrow mb-2.5 px-1">Căn cứ cảnh báo</h3>
      {scenarios.length > 0 && (
        <div className="mb-3 rounded-[14px] border border-line bg-canvas px-4 py-3.5">
          <p className="text-[13px] text-muted">Mẫu có điểm tương đồng</p>
          {scenarios.map((scenario) => (
            <div key={scenario.id} className="mt-2">
              <p className="text-[16px] font-medium text-ink">{scenario.title_vi}</p>
              <ol className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[14px] text-subtle">
                {scenario.stages_vi.map((stage, index) => (
                  <li key={stage} className="flex items-center gap-2">
                    {index > 0 && (
                      <span aria-hidden className="text-muted">
                        →
                      </span>
                    )}
                    {stage}
                  </li>
                ))}
              </ol>
            </div>
          ))}
        </div>
      )}
      <div className="space-y-3">
        {findings.slice(0, 3).map((finding, index) => (
          <Finding key={finding.code} finding={finding} index={index} />
        ))}
      </div>
      {findings.length > 3 && (
        <p className="mt-2 px-1 text-[14px] text-muted">
          Hiển thị 3/{findings.length} nhóm dấu hiệu; kết luận vẫn lấy từ toàn bộ kết quả backend.
        </p>
      )}
      <p className="mt-3 px-1 text-[14px] text-muted">
        Đối chiếu hành vi với hướng dẫn đã biên soạn; không phải tra cứu blacklist, xác minh danh
        tính hoặc giao dịch.
      </p>
    </div>
  );
}

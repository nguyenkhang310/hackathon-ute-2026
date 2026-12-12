import { useId, useState, type KeyboardEvent } from "react";
import type { Datum, Series } from "./BarChart";
import { useWidth } from "./useWidth";

const HEIGHT = 300;
const PAD = { top: 24, right: 34, bottom: 38, left: 8 };

/** Smooth connectors stay between their endpoints; no invented intermediate data. */
function linePath(points: { x: number; y: number }[]) {
  return points
    .map((p, i) => {
      if (!i) return `M ${p.x} ${p.y}`;
      const previous = points[i - 1];
      const middle = (previous.x + p.x) / 2;
      return `C ${middle} ${previous.y}, ${middle} ${p.y}, ${p.x} ${p.y}`;
    })
    .join(" ");
}

export default function TrendChart({
  data,
  series,
  ariaLabel,
}: {
  data: Datum[];
  series: Series[];
  ariaLabel: string;
}) {
  const [ref, measured] = useWidth<HTMLDivElement>();
  const width = Math.max(0, measured);
  const [active, setActive] = useState<number | null>(null);
  const [hidden, setHidden] = useState<string[]>([]);
  const uid = useId().replace(/:/g, "");
  const visible = series.filter((s) => !hidden.includes(s.key));
  const selected = active !== null && data.length ? Math.min(active, data.length - 1) : null;
  const peak = Math.max(1, ...data.flatMap((d) => visible.map((s) => d.values[s.key] ?? 0)));
  const step = Math.max(1, Math.ceil(peak / 4));
  const maximum = step * 4;
  const innerWidth = Math.max(0, width - PAD.left - PAD.right);
  const bottom = HEIGHT - PAD.bottom;
  const plotHeight = bottom - PAD.top;
  const x = (i: number) => PAD.left + (data.length > 1 ? i / (data.length - 1) : 0.5) * innerWidth;
  const y = (value: number) => bottom - (value / maximum) * plotHeight;
  const labelEvery = Math.max(1, Math.ceil(data.length / (width < 450 ? 4 : 7)));

  function keyboard(event: KeyboardEvent<SVGSVGElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End", "Escape"].includes(event.key)) return;
    event.preventDefault();
    if (event.key === "Escape") return setActive(null);
    if (event.key === "Home") return setActive(0);
    if (event.key === "End") return setActive(Math.max(0, data.length - 1));
    const next = (selected ?? data.length - 1) + (event.key === "ArrowLeft" ? -1 : 1);
    setActive(Math.max(0, Math.min(data.length - 1, next)));
  }

  return (
    <div className="min-w-0">
      <div aria-label="Đường dữ liệu" className="mb-3 flex flex-wrap gap-x-5 gap-y-2">
        {series.map((s) => (
          <button
            type="button"
            key={s.key}
            aria-pressed={!hidden.includes(s.key)}
            disabled={visible.length === 1 && !hidden.includes(s.key)}
            onClick={() =>
              setHidden((current) =>
                current.includes(s.key)
                  ? current.filter((key) => key !== s.key)
                  : [...current, s.key],
              )
            }
            className="flex min-h-8 items-center gap-2 text-[12.5px] text-subtle transition-opacity aria-[pressed=false]:opacity-35"
          >
            <span className="size-2 shrink-0 rounded-full" style={{ background: s.color }} />
            {s.label}
          </button>
        ))}
      </div>

      <div ref={ref} className="relative h-[300px] w-full select-none">
        {width > 0 && data.length > 0 && (
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            tabIndex={0}
            aria-label={ariaLabel}
            aria-describedby={`${uid}-help`}
            className="block w-full rounded-xl outline-offset-4"
            onKeyDown={keyboard}
            onFocus={() => setActive(data.length - 1)}
            onBlur={() => setActive(null)}
            onPointerMove={(event) => {
              const position = event.clientX - event.currentTarget.getBoundingClientRect().left;
              setActive(
                Math.max(
                  0,
                  Math.min(
                    data.length - 1,
                    Math.round(
                      ((position - PAD.left) / Math.max(1, innerWidth)) * (data.length - 1),
                    ),
                  ),
                ),
              );
            }}
            onPointerLeave={(event) => {
              if (event.pointerType === "mouse") setActive(null);
            }}
          >
            <title>{ariaLabel}</title>
            <defs>
              <linearGradient id={`${uid}-area`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={visible[0]?.color} stopOpacity="0.08" />
                <stop offset="100%" stopColor={visible[0]?.color} stopOpacity="0" />
              </linearGradient>
            </defs>
            {Array.from({ length: 5 }, (_, i) => i * step).map((tick) => (
              <g key={tick}>
                <line
                  x1={PAD.left}
                  x2={width - PAD.right}
                  y1={y(tick)}
                  y2={y(tick)}
                  stroke="#e5e8eb"
                  strokeOpacity={tick ? 0.7 : 1}
                />
                <text
                  x={width - PAD.right + 12}
                  y={y(tick)}
                  dy="0.35em"
                  fontSize="11"
                  fill="#8a929b"
                >
                  {tick}
                </text>
              </g>
            ))}
            {/* Muted activity bars share the same scale; these are daily counts. */}
            {data.map((d, i) => {
              const value = d.values.total ?? 0;
              const barHeight = Math.min(25, (value / maximum) * 25);
              return (
                <rect
                  key={i}
                  x={x(i) - 2}
                  y={bottom - barHeight}
                  width={4}
                  height={barHeight}
                  rx={1.5}
                  fill="#d7dce1"
                  opacity={0.7}
                />
              );
            })}
            {visible.map((s, i) => {
              const points = data.map((d, index) => ({ x: x(index), y: y(d.values[s.key] ?? 0) }));
              const path = linePath(points);
              const last = points[points.length - 1];
              return (
                <g key={s.key}>
                  {i === 0 && (
                    <path
                      d={`${path} L ${last.x} ${bottom} L ${points[0].x} ${bottom} Z`}
                      fill={`url(#${uid}-area)`}
                    />
                  )}
                  <path
                    data-series={s.key}
                    d={path}
                    fill="none"
                    stroke={s.color}
                    strokeWidth={2}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                  <circle
                    cx={last.x}
                    cy={last.y}
                    r={3.5}
                    stroke={s.color}
                    strokeWidth={1.8}
                    fill="#fafbfc"
                  />
                </g>
              );
            })}
            {selected !== null && (
              <g>
                <line
                  x1={x(selected)}
                  x2={x(selected)}
                  y1={PAD.top}
                  y2={bottom}
                  stroke="#8b949e"
                  strokeWidth={1}
                  strokeDasharray="3 4"
                />
                {visible.map((s) => (
                  <circle
                    key={s.key}
                    cx={x(selected)}
                    cy={y(data[selected].values[s.key] ?? 0)}
                    r={4}
                    fill="white"
                    stroke={s.color}
                    strokeWidth={2}
                  />
                ))}
              </g>
            )}
            {data.map(
              (d, i) =>
                (i % labelEvery === 0 || i === data.length - 1) && (
                  <text
                    key={i}
                    x={x(i)}
                    y={HEIGHT - 14}
                    textAnchor={i === 0 ? "start" : i === data.length - 1 ? "end" : "middle"}
                    fontSize="11"
                    fill="#8a929b"
                  >
                    {d.label}
                  </text>
                ),
            )}
          </svg>
        )}
        {selected !== null && width > 0 && (
          <div
            role="tooltip"
            className="pointer-events-none absolute z-10 w-[210px] rounded-xl border border-white bg-white/95 p-3.5 shadow-[0_6px_28px_rgb(16_24_40/0.13)] backdrop-blur-sm"
            style={{
              left: Math.max(
                0,
                Math.min(
                  width - 214,
                  x(selected) > width / 2 ? x(selected) - 224 : x(selected) + 16,
                ),
              ),
              top: 20,
            }}
          >
            <p className="mb-3 text-[12px] font-medium text-ink">
              {data[selected].title ?? data[selected].label}
            </p>
            {visible.map((s) => (
              <div key={s.key} className="mt-2 flex items-center gap-2 text-[12px] text-subtle">
                <span className="size-1.5 rounded-full" style={{ background: s.color }} />
                <span className="flex-1">{s.label}</span>
                <span className="font-medium tabular-nums" style={{ color: s.color }}>
                  {data[selected].values[s.key] ?? 0}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
      <p id={`${uid}-help`} className="sr-only">
        Rê chuột hoặc chạm để xem từng ngày. Dùng phím mũi tên, Home và End để chọn ngày; Escape để
        đóng.
      </p>
      <div className="flex items-center justify-between gap-3 border-t border-[#e5e8eb] pt-3 text-[11px] text-muted">
        <span>Trong phiên này · có dữ liệu mẫu</span>
        <span>Lượt / ngày</span>
      </div>
    </div>
  );
}

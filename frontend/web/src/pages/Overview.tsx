import { useMemo, useState } from "react";
import I from "../components/icons";
import TrendChart from "../components/ui/TrendChart";
import CardHeader from "../components/ui/CardHeader";
import RiskChip from "../components/ui/RiskChip";
import { useApp } from "../lib/app";
import { DAY, dayLabel, shortDate, startOfDay, timeAgo } from "../lib/format";
import { RISK, RISK_ORDER } from "../lib/labels";
import { SCREENS, screenById } from "../lib/screens";
import { usePendingCount } from "../lib/aiDefenseStore";
import { useStore } from "../lib/store";
import type { RiskLevel } from "../lib/types";

export default function Overview() {
  const { history, share, contacts } = useStore();
  const pendingProposals = usePendingCount();
  const { navigate, openHistory } = useApp();
  const [period, setPeriod] = useState(7);

  const week = useMemo(() => {
    const today = startOfDay(Date.now());
    const days = Array.from({ length: period }, (_, i) => ({
      start: today - (period - 1 - i) * DAY,
      total: 0,
      alerts: 0,
      clear: 0,
    }));
    const totals: Record<RiskLevel, number> = { DANGEROUS: 0, SUSPICIOUS: 0, SAFE: 0, UNKNOWN: 0 };
    const previous: Record<RiskLevel, number> = {
      DANGEROUS: 0,
      SUSPICIOUS: 0,
      SAFE: 0,
      UNKNOWN: 0,
    };
    let all = 0;
    for (const e of history) {
      if (e.createdAt >= days[0].start - period * DAY && e.createdAt < days[0].start) {
        previous[e.response.risk_level] += 1;
      }
      const d = days.find((x) => e.createdAt >= x.start && e.createdAt < x.start + DAY);
      if (!d) continue;
      d.total += 1;
      if (["DANGEROUS", "SUSPICIOUS"].includes(e.response.risk_level)) d.alerts += 1;
      if (e.response.risk_level === "SAFE") d.clear += 1;
      totals[e.response.risk_level] += 1;
      all += 1;
    }
    return { days, totals, all, previous };
  }, [history, period]);

  const perScreen = (id: string) =>
    history.filter((e) => e.screen === id && e.createdAt >= week.days[0].start).length;
  const pct = (n: number) => (week.all ? Math.round((n / week.all) * 100) : 0);
  const previousAll = Object.values(week.previous).reduce((sum, value) => sum + value, 0);
  const change = (value: number, previous: number, betterWhen: "up" | "down") => {
    if (!previous) return null;
    const delta = Math.round(((value - previous) / previous) * 100);
    return {
      label: `${delta > 0 ? "+" : ""}${delta}%`,
      color: delta === 0 ? "#8b929b" : delta > 0 === (betterWhen === "up") ? "#51a18b" : "#df6c82",
    };
  };
  const alerts = week.totals.DANGEROUS + week.totals.SUSPICIOUS;
  const stats = [
    {
      label: "Lượt kiểm tra",
      value: String(week.all),
      note: `${period} ngày`,
      color: "#8b929b",
      delta: change(week.all, previousAll, "up"),
    },
    {
      label: RISK.DANGEROUS.short,
      value: String(week.totals.DANGEROUS),
      note: `${pct(week.totals.DANGEROUS)}%`,
      color: "#df6c82",
      delta: change(week.totals.DANGEROUS, week.previous.DANGEROUS, "down"),
    },
    {
      label: RISK.SUSPICIOUS.short,
      value: String(week.totals.SUSPICIOUS),
      note: `${pct(week.totals.SUSPICIOUS)}%`,
      color: "#d59a33",
      delta: change(week.totals.SUSPICIOUS, week.previous.SUSPICIOUS, "down"),
    },
    {
      label: RISK.SAFE.short,
      value: String(week.totals.SAFE),
      note: `${pct(week.totals.SAFE)}%`,
      color: "#51a18b",
      delta: change(week.totals.SAFE, week.previous.SAFE, "up"),
    },
    {
      label: RISK.UNKNOWN.short,
      value: String(week.totals.UNKNOWN),
      note: `${pct(week.totals.UNKNOWN)}%`,
      color: "#8b929b",
      delta: change(week.totals.UNKNOWN, week.previous.UNKNOWN, "down"),
    },
    {
      label: "Tỷ lệ cảnh báo",
      value: `${pct(alerts)}%`,
      note: `${alerts} lượt`,
      color: "#d59a33",
      delta: null,
    },
  ];
  const sharingWith = contacts.filter((c) => c.status === "accepted" && c.alerts).length;

  const row =
    "flex w-full items-center gap-3 px-5 py-3 text-left transition-colors hover:bg-canvas";

  return (
    <div className="space-y-5">
      {/* Stats strip */}
      <section
        aria-label={`Chỉ số ${period} ngày qua`}
        className="rounded-[25px] bg-[#f1f2f4] p-1.5 shadow-[inset_0_1px_3px_rgb(16_24_40/0.04),0_8px_28px_rgb(16_24_40/0.025)]"
      >
        <div className="grid grid-cols-2 overflow-hidden rounded-[19px] border border-white bg-gradient-to-b from-white to-[#fdfdfe] shadow-[0_7px_20px_rgb(16_24_40/0.065)] sm:grid-cols-3 xl:grid-cols-6">
          {stats.map((s, i) => (
            <div
              key={s.label}
              data-metric={s.label}
              className="relative min-w-0 px-4 py-[19px] transition-colors hover:bg-[#fafbfc] sm:px-5"
            >
              <p className="truncate text-[14px] leading-5 text-muted" title={s.label}>
                {s.label}
              </p>
              <div className="mt-1 flex min-h-7 flex-wrap items-baseline gap-x-2 gap-y-1">
                <span className="text-[30px] leading-none font-semibold tracking-[-0.045em] text-[#252932] tabular-nums">
                  {s.value}
                </span>
                <span
                  className="text-[13px] leading-none font-medium tabular-nums"
                  style={{ color: s.delta?.color ?? s.color }}
                  title={
                    s.delta
                      ? `Thay đổi so với ${period} ngày trước, trong lịch sử phiên này`
                      : i === 0
                        ? "Khoảng thời gian đang chọn"
                        : i === 5
                          ? "Số lượt có cảnh báo trong tổng lượt kiểm tra"
                          : "Tỷ trọng trong tổng lượt kiểm tra"
                  }
                >
                  {s.delta?.label ?? s.note}
                </span>
              </div>
              {i < stats.length - 1 && (
                <span
                  aria-hidden
                  className={`pointer-events-none absolute top-5 right-0 bottom-5 w-px bg-gradient-to-b from-transparent via-[#e4e6e9] to-transparent ${i % 2 === 1 ? "hidden sm:block" : ""} ${i % 3 === 2 ? "sm:hidden xl:block" : ""}`}
                />
              )}
            </div>
          ))}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Chart */}
        <section className="rounded-[22px] border border-[#e9ebee] bg-white/80 p-4 shadow-[inset_0_1px_0_white,0_2px_8px_rgb(16_24_40/0.02)] sm:p-6 lg:col-span-8">
          <CardHeader
            title="Xu hướng kiểm tra"
            action={
              <div className="relative">
                <select
                  aria-label="Khoảng thời gian biểu đồ"
                  value={period}
                  onChange={(e) => setPeriod(Number(e.target.value))}
                  className="min-h-11 appearance-none rounded-[10px] border border-[#ebedf0] bg-white py-1.5 pr-8 pl-3 text-[14px] font-medium text-ink shadow-sm outline-offset-2"
                >
                  <option value={7}>7 ngày</option>
                  <option value={14}>14 ngày</option>
                  <option value={30}>30 ngày</option>
                </select>
                <I.ChevronDown className="pointer-events-none absolute top-2.5 right-2 size-3.5 text-muted" />
              </div>
            }
          />
          <TrendChart
            key={period}
            ariaLabel={`Xu hướng kiểm tra ${period} ngày qua: ${week.all} lượt, gồm dữ liệu mẫu trong phiên`}
            series={[
              { key: "total", label: "Tổng kiểm tra", color: "#238aca" },
              { key: "alerts", label: "Có cảnh báo", color: "#ee991d" },
              { key: "clear", label: "Chưa thấy dấu hiệu", color: "#9ba3ad" },
            ]}
            data={week.days.map((d, i) => ({
              label: i === period - 1 ? "Hôm nay" : shortDate(d.start),
              title: dayLabel(d.start),
              values: { total: d.total, alerts: d.alerts, clear: d.clear },
            }))}
          />
        </section>

        {/* Breakdown */}
        <section className="card flex flex-col p-6 lg:col-span-4">
          <CardHeader title="Theo mức nguy cơ" />
          <ul className="flex flex-1 flex-col justify-evenly gap-6">
            {RISK_ORDER.map((r) => (
              <li key={r}>
                <div className="flex items-baseline justify-between text-[15px]">
                  <span className="text-ink">{RISK[r].short}</span>
                  <span className="text-muted tabular-nums">
                    <span className="text-ink">{week.totals[r]}</span> · {pct(week.totals[r])}%
                  </span>
                </div>
                <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-hover">
                  <div
                    className="h-full rounded-full bg-amber"
                    style={{ width: `${pct(week.totals[r])}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </section>

        {/* Recent */}
        <section className="card overflow-hidden lg:col-span-8 lg:self-start">
          <div className="px-6 pt-5">
            <CardHeader
              title="Gần đây"
              action={
                <button
                  type="button"
                  onClick={() => navigate("history")}
                  className="btn btn-plain min-h-11"
                >
                  Xem tất cả
                </button>
              }
            />
          </div>
          <ul className="divide-y divide-line border-t border-line">
            {history.slice(0, 6).map((e) => (
              <li key={e.id}>
                <button type="button" onClick={() => openHistory(e.id)} className={`${row} px-6`}>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[16px] text-ink">{e.title}</span>
                    <span className="block text-[14px] text-muted">
                      {screenById(e.screen).nav} · {timeAgo(e.createdAt)}
                    </span>
                  </span>
                  <RiskChip level={e.response.risk_level} />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <div className="space-y-5 lg:col-span-4">
          <section className="card overflow-hidden">
            <div className="px-5 pt-5">
              <CardHeader title="Kiểm tra nhanh" />
            </div>
            <ul className="divide-y divide-line border-t border-line">
              {SCREENS.map((s) => (
                <li key={s.id}>
                  <button type="button" onClick={() => navigate(s.id)} className={row}>
                    <span className="min-w-0 flex-1 truncate text-[16px] text-ink">{s.nav}</span>
                    <span className="text-[14px] text-muted tabular-nums">{perScreen(s.id)}</span>
                    <I.ChevronRight className="size-5 text-[#b0b3b8]" />
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <section className="card overflow-hidden">
            <ul className="divide-y divide-line">
              <li>
                <button type="button" onClick={() => navigate("agents")} className={row}>
                  <span className="min-w-0 flex-1 truncate text-[16px] text-ink">
                    Chờ phê duyệt
                  </span>
                  <span className="text-[14px] text-muted tabular-nums">{pendingProposals}</span>
                  <I.ChevronRight className="size-5 text-[#b0b3b8]" />
                </button>
              </li>
              <li>
                <button type="button" onClick={() => navigate("contacts")} className={row}>
                  <span className="min-w-0 flex-1 truncate text-[16px] text-ink">
                    Người thân nhận cảnh báo
                  </span>
                  <span className="text-[14px] text-muted tabular-nums">
                    {share.highRisk ? sharingWith : "Tắt"}
                  </span>
                  <I.ChevronRight className="size-5 text-[#b0b3b8]" />
                </button>
              </li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}

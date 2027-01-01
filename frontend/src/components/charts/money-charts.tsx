/** The charts about money: where the price goes, and which way to work earns most. */
import { Bar, BarChart, Cell, LabelList, ReferenceLine, XAxis, YAxis } from "recharts";
import { ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { useIsMobile } from "@/hooks/use-mobile";
import { getLang, num, pct, sar, t, tx } from "@/lib/i18n";

/** The parts of our cost. We leave out the ones that are zero. */
export function listCosts(cost: any): { name: string; amount: number }[] {
  return [
    { name: t("Our team"), amount: cost.team_cost },
    { name: t("The partner's share"), amount: cost.partner_cost },
    { name: t("Overhead"), amount: cost.overhead },
    { name: t("Other costs"), amount: cost.other_costs },
    { name: t("Money kept for surprises"), amount: cost.reserve },
    { name: t("Bank guarantee"), amount: cost.guarantee },
  ].filter((part) => part.amount > 0);
}

/** The height of one row. The slides are compact, so they fit on a laptop without scrolling. */
const COST_ROW = { normal: 34, compact: 26 };
const MARGIN_ROW = { normal: 52, compact: 37 };
type Size = "normal" | "compact";
/** Phones have less room, so the names get less and the numbers get more. */
const getNameWidth = (isMobile: boolean) => (isMobile ? 104 : 166);

/** From the price at the top, each cost takes a piece away. What is left at the bottom is the profit. */
export function PriceToProfitChart({
  cost,
  size = "normal",
  isNarrow = false,
}: {
  cost: any;
  size?: Size;
  isNarrow?: boolean;
}) {
  const isArabic = getLang() === "ar";
  const isMobile = useIsMobile() || isNarrow;
  const nameWidth = getNameWidth(isMobile);
  let left = cost.contract_value;
  const costRows = listCosts(cost).map(({ name, amount }) => {
    left -= amount;
    return {
      name,
      amount,
      range: [left, left + amount],
      label: `−${num(Math.round(amount))}`,
      color: "var(--chart-2)",
    };
  });
  const isLoss = cost.profit < 0;
  const rows = [
    {
      name: cost.our_price ? t("Our price, estimated") : t("Contract value"),
      amount: cost.contract_value,
      range: [0, cost.contract_value],
      label: num(Math.round(cost.contract_value)),
      color: "var(--chart-1)",
    },
    ...costRows,
    {
      name: isLoss ? t("Loss") : t("Profit"),
      amount: cost.profit,
      range: isLoss ? [cost.profit, 0] : [0, cost.profit],
      label: num(Math.round(cost.profit)).replace("-", "−"),
      color: isLoss || !cost.good_enough ? "var(--danger)" : "var(--success)",
    },
  ];
  const highest = Math.max(cost.contract_value, 1);
  return (
    <figure>
      <ChartContainer
        config={{}}
        dir="ltr"
        className="aspect-auto w-full"
        style={{ height: rows.length * COST_ROW[size] }}
        aria-hidden
      >
        <BarChart data={rows} layout="vertical" margin={{ top: 0, bottom: 0, left: 0, right: 0 }} barSize={16}>
          <XAxis
            type="number"
            hide
            reversed={isArabic}
            domain={[Math.min(0, cost.profit * 1.1), highest * (isMobile ? 1.6 : 1.35)]}
            allowDataOverflow
          />
          <YAxis
            type="category"
            interval={0} // show every name
            dataKey="name"
            orientation={isArabic ? "right" : "left"}
            width={nameWidth}
            axisLine={false}
            tickLine={false}
            tick={<NameTick width={nameWidth} isArabic={isArabic} />}
          />
          <ChartTooltip
            cursor={{ fill: "var(--muted)" }}
            content={({ active, payload }) => {
              const row = payload?.[0]?.payload;
              if (!active || !row) return null;
              const share = Math.round((Math.abs(row.amount) / cost.contract_value) * 1000) / 10;
              return (
                <div
                  className="rounded-lg border bg-popover px-3 py-2 text-xs shadow-md"
                  dir={isArabic ? "rtl" : "ltr"}
                >
                  <p className="font-medium">{row.name}</p>
                  <p className="text-muted-foreground tabular-nums">
                    {sar(row.amount)} · {t("{n} of the price", { n: pct(share) })}
                  </p>
                </div>
              );
            }}
          />
          <Bar dataKey="range" radius={2} isAnimationActive={false}>
            {rows.map((row) => (
              <Cell key={row.name} fill={row.color} />
            ))}
            <LabelList dataKey="label" position="right" className="fill-foreground tabular-nums" fontSize={13} />
          </Bar>
        </BarChart>
      </ChartContainer>
      <figcaption className="sr-only">{rows.map((row) => `${row.name}: ${sar(row.amount)}`).join(". ")}</figcaption>
    </figure>
  );
}

type Way = { delivery_option: string; delivery_name: string; margin_pct: number; good_enough: boolean };

/** The agent may compare the ways more than once. We show each way one time. */
export const uniqueWays = (ways: any[]): Way[] => [
  ...new Map<string, Way>(ways.map((way) => [way.delivery_option, way])).values(),
];

type MarginChartProps = { ways: Way[]; minimum: number; size?: Size; isNarrow?: boolean };

/** The margin of each way to work. The dashed line is the lowest margin we accept. */
export function MarginChart({ ways, minimum, size = "normal", isNarrow = false }: MarginChartProps) {
  const isArabic = getLang() === "ar";
  const isMobile = useIsMobile() || isNarrow;
  const nameWidth = getNameWidth(isMobile);
  const margins = ways.map((way) => way.margin_pct);
  const rows = ways.map((way) => ({
    ...way,
    name: tx(way.delivery_name),
    label: `${way.margin_pct}%`.replace("-", "−"),
  }));
  return (
    <figure>
      <ChartContainer
        config={{}}
        dir="ltr"
        className="aspect-auto w-full"
        style={{ height: rows.length * MARGIN_ROW[size] + 22 }}
        aria-hidden
      >
        <BarChart data={rows} layout="vertical" margin={{ top: 22, bottom: 0, left: 0, right: 0 }} barSize={16}>
          <XAxis
            type="number"
            hide
            reversed={isArabic}
            domain={[
              Math.min(0, ...margins) * (isMobile ? 3 : 2.1),
              Math.max(minimum, ...margins) * (isMobile ? 1.8 : 1.35),
            ]}
          />
          <YAxis
            type="category"
            interval={0} // show every name
            dataKey="name"
            orientation={isArabic ? "right" : "left"}
            width={nameWidth}
            axisLine={false}
            tickLine={false}
            tick={<NameTick width={nameWidth} isArabic={isArabic} />}
          />
          <ReferenceLine
            x={minimum}
            stroke="var(--muted-foreground)"
            strokeDasharray="3 3"
            label={{
              value: `\u2068${t("Our minimum {n}", { n: pct(minimum) })}\u2069`, // keeps the Arabic word order
              position: "top",
              fill: "var(--muted-foreground)",
              fontSize: 12,
            }}
          />
          <Bar dataKey="margin_pct" radius={2} isAnimationActive={false}>
            {rows.map((row) => (
              <Cell key={row.name} fill={row.good_enough ? "var(--success)" : "var(--chart-2)"} />
            ))}
            <LabelList dataKey="label" position="right" className="fill-foreground tabular-nums" fontSize={13} />
          </Bar>
        </BarChart>
      </ChartContainer>
      <figcaption className="sr-only">{rows.map((row) => `${row.name}: ${row.label}`).join(". ")}</figcaption>
    </figure>
  );
}

type NameTickProps = { y?: number; payload?: { value: string }; width: number; isArabic: boolean };

/** The name of a bar. A long name takes two lines. */
function NameTick({ y, payload, width, isArabic }: NameTickProps) {
  return (
    <foreignObject
      style={{ x: isArabic ? `calc(100% - ${width - 8}px)` : 0 }}
      y={(y ?? 0) - 26}
      width={width - 8}
      height={52}
    >
      <div
        dir={isArabic ? "rtl" : "ltr"}
        className="flex h-13 items-center text-[0.8125rem] leading-tight text-muted-foreground"
      >
        {payload?.value}
      </div>
    </foreignObject>
  );
}

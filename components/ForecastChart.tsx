"use client";

import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TrajectoryPoint } from "@/lib/types";

type ChartPoint = {
  timestamp: string;
  label: string;
  historical?: number;
  forecast?: number;
  lower?: number;
  upper?: number;
  band?: number;
  rent?: number;
};

const currency = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

export function ForecastChart({
  historical,
  forecast,
}: {
  historical: TrajectoryPoint[];
  forecast: TrajectoryPoint[];
}) {
  const data: ChartPoint[] = [
    ...historical.map((point) => ({
      timestamp: point.timestamp,
      label: formatMonth(point.timestamp),
      historical: point.home_value,
      rent: point.rent,
    })),
    ...forecast.map((point) => ({
      timestamp: point.timestamp,
      label: formatMonth(point.timestamp),
      forecast: point.home_value,
      lower: point.lower_bound ?? undefined,
      upper: point.upper_bound ?? undefined,
      band:
        point.lower_bound != null && point.upper_bound != null
          ? point.upper_bound - point.lower_bound
          : undefined,
      rent: point.rent,
    })),
  ];

  return (
    <div className="zen-chart h-[560px] rounded-[2.75rem] p-5 sm:p-7">
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.26em] text-stone-500">
            Historical to 5-year forecast
          </p>
          <h2 className="mt-2 text-3xl font-light tracking-[-0.05em] text-stone-50 sm:text-5xl">
            Segment valuation trajectory
          </h2>
        </div>
        <div className="flex items-center gap-4 text-xs text-stone-500">
          <span className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-[#d5c7a3]" />
            Historical
          </span>
          <span className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-[#bed6b9]" />
            Forecast
          </span>
        </div>
      </div>
      <ResponsiveContainer width="100%" height="84%">
        <ComposedChart data={data} margin={{ left: 0, right: 8, top: 24, bottom: 0 }}>
          <defs>
            <linearGradient id="forecastBand" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="#bed6b9" stopOpacity={0.2} />
              <stop offset="100%" stopColor="#d5c7a3" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="rgba(214, 211, 209, 0.08)" vertical={false} />
          <XAxis
            dataKey="label"
            minTickGap={44}
            tick={{ fill: "#a8a29e", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            width={84}
            tickFormatter={(value) => `$${Math.round(Number(value) / 1000)}k`}
            tick={{ fill: "#a8a29e", fontSize: 12 }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            cursor={{ stroke: "rgba(190, 214, 185, 0.32)", strokeWidth: 1 }}
            content={({ active, payload, label }) => {
              if (!active || !payload?.length) return null;
              const row = payload[0]?.payload as ChartPoint;
              const value = row.forecast ?? row.historical ?? 0;
              return (
                <div className="rounded-2xl border border-stone-200/10 bg-[#0c0f0b]/95 p-4 shadow-2xl shadow-black/40">
                  <p className="text-xs uppercase tracking-[0.24em] text-stone-500">{label}</p>
                  <p className="mt-2 text-lg font-semibold text-stone-50">{currency.format(value)}</p>
                  <p className="mt-1 text-sm text-stone-400">
                    Profile rent: {currency.format(row.rent ?? 0)}/mo
                  </p>
                  {row.lower && row.upper ? (
                    <p className="mt-1 text-sm text-[#dbe8d3]">
                      Range: {currency.format(row.lower)} - {currency.format(row.upper)}
                    </p>
                  ) : null}
                </div>
              );
            }}
          />
          <Area
            dataKey="lower"
            stackId="band"
            stroke="transparent"
            fill="transparent"
            connectNulls
            isAnimationActive={false}
          />
          <Area
            dataKey="band"
            stackId="band"
            stroke="transparent"
            fill="url(#forecastBand)"
            connectNulls
            isAnimationActive={false}
          />
          <Line
            dataKey="historical"
            type="monotone"
            stroke="#d5c7a3"
            strokeWidth={2.5}
            dot={false}
            connectNulls
          />
          <Line
            dataKey="forecast"
            type="monotone"
            stroke="#bed6b9"
            strokeWidth={2.5}
            strokeDasharray="6 8"
            dot={false}
            connectNulls
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function formatMonth(value: string) {
  return new Intl.DateTimeFormat("en-US", { month: "short", year: "2-digit", timeZone: "UTC" }).format(
    new Date(value),
  );
}

"use client";

import { motion } from "framer-motion";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import type { MetricCard as MetricCardType } from "@/lib/types";

const sentimentStyles = {
  positive: "text-[#bed6b9]",
  neutral: "text-[#d5c7a3]",
  negative: "text-rose-200",
};

export function MetricCard({ metric, index }: { metric: MetricCardType; index: number }) {
  const Icon =
    metric.sentiment === "positive" ? ArrowUpRight : metric.sentiment === "negative" ? ArrowDownRight : Minus;

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.06 * index, duration: 0.45, ease: "easeOut" }}
      className="grid gap-4 py-5 sm:grid-cols-[1fr_auto_1fr] sm:items-center"
    >
      <div className="flex items-center gap-3">
        <span className={sentimentStyles[metric.sentiment]}>
          <Icon className="h-4 w-4" />
        </span>
        <p className="text-sm font-medium text-stone-300">{metric.label}</p>
      </div>
      <div className="text-3xl font-light tracking-[-0.05em] text-stone-50">{metric.value}</div>
      <p className="text-sm leading-6 text-stone-500 sm:text-right">{metric.change}</p>
    </motion.div>
  );
}

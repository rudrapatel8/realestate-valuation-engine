"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  Activity,
  BedDouble,
  Command,
  DatabaseZap,
  Home as HomeIcon,
  KeyRound,
  Loader2,
  MapPin,
  Search,
  SlidersHorizontal,
  Sparkles,
  TrendingUp,
  Waves,
} from "lucide-react";
import { ForecastChart } from "@/components/ForecastChart";
import { MetricCard } from "@/components/MetricCard";
import { fetchPrediction } from "@/lib/api";
import type { PredictionResponse, PropertyType } from "@/lib/types";

const propertyOptions: Array<{ value: PropertyType; label: string; note: string }> = [
  { value: "single_family", label: "Single-family", note: "Detached benchmark" },
  { value: "condo", label: "Condo", note: "Lower entry basis" },
  { value: "townhouse", label: "Townhouse", note: "Attached ownership" },
  { value: "multifamily", label: "Small multifamily", note: "2-4 unit income lens" },
];

const bedroomOptions = [0, 1, 2, 3, 4, 5];

type SearchProfile = {
  zipCode: string;
  propertyType: PropertyType;
  bedrooms: number;
};

export default function Home() {
  const [searchProfile, setSearchProfile] = useState<SearchProfile>({
    zipCode: "08873",
    propertyType: "single_family",
    bedrooms: 3,
  });
  const [query, setQuery] = useState("08873");
  const [propertyType, setPropertyType] = useState<PropertyType>("single_family");
  const [bedrooms, setBedrooms] = useState(3);
  const [data, setData] = useState<PredictionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isMounted, setIsMounted] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setIsMounted(true);
  }, []);

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === "/" && document.activeElement !== inputRef.current) {
        event.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  useEffect(() => {
    let ignore = false;
    setIsLoading(true);
    setError(null);

    fetchPrediction(searchProfile.zipCode, searchProfile.propertyType, searchProfile.bedrooms)
      .then((payload) => {
        if (!ignore) setData(payload);
      })
      .catch((err: Error) => {
        if (!ignore) setError(err.message);
      })
      .finally(() => {
        if (!ignore) setIsLoading(false);
      });

    return () => {
      ignore = true;
    };
  }, [searchProfile]);

  const sourceSummary = useMemo(() => {
    if (!data) return "Loading sources";
    return Object.entries(data.data_sources)
      .map(([name, source]) => `${name}: ${source.replaceAll("_", " ")}`)
      .join(" / ");
  }, [data]);

  const currentProfileLabel = data?.property_profile.description ?? "3-bedroom single-family benchmark";
  const profileMultiplierLabel = data
    ? `${data.property_profile.value_multiplier.toFixed(2)}x value / ${data.property_profile.rent_multiplier.toFixed(
        2,
      )}x rent`
    : "Profile multipliers loading";

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleaned = query.replace(/\D/g, "");
    if (cleaned.length !== 5) {
      setError("Enter a valid 5-digit US zip code.");
      return;
    }
    setSearchProfile({ zipCode: cleaned, propertyType, bedrooms });
  }

  if (!isMounted) {
    return (
      <main className="min-h-screen px-5 py-5 text-stone-100">
        <div className="mx-auto max-w-7xl border-b border-stone-300/10 py-4">
          <p className="text-sm font-medium tracking-[0.32em] text-stone-300">Estate Signal</p>
          <p className="mt-1 text-xs text-stone-500">Preparing the valuation room...</p>
        </div>
      </main>
    );
  }

  return (
    <main className="min-h-screen overflow-hidden px-5 pb-16 text-stone-100 sm:px-7 lg:px-10">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(circle_at_18%_10%,rgba(163,136,91,0.16),transparent_28rem),radial-gradient(circle_at_88%_16%,rgba(87,119,108,0.13),transparent_30rem),linear-gradient(140deg,#0b0d0a_0%,#12140f_44%,#071011_100%)]" />
      <div className="pointer-events-none fixed left-1/2 top-0 h-[46rem] w-[46rem] -translate-x-1/2 rounded-full border border-stone-200/[0.035]" />
      <div className="pointer-events-none fixed inset-0 bg-[linear-gradient(rgba(231,229,228,0.035)_1px,transparent_1px)] bg-[size:100%_72px] [mask-image:linear-gradient(to_bottom,black,transparent_84%)]" />

      <nav className="relative z-30 mx-auto flex max-w-7xl items-center justify-between border-b border-stone-200/10 py-5">
        <div>
          <p className="text-sm font-medium tracking-[0.36em] text-stone-200">Estate Signal</p>
          <p className="mt-1 text-xs text-stone-500">quiet local valuation room</p>
        </div>
        <div className="hidden items-center gap-3 text-xs text-stone-500 sm:flex">
          <span>{data?.demo_mode ? "No-key mode" : "Live API"}</span>
          <span className="h-1 w-1 rounded-full bg-stone-600" />
          <div>
            <Command className="mr-1.5 inline h-3.5 w-3.5" />
            Press / to refocus
          </div>
        </div>
      </nav>

      <section className="relative mx-auto max-w-7xl pt-12">
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55, ease: "easeOut" }}
          className="grid gap-10 lg:grid-cols-[0.88fr_1.12fr] lg:items-start"
        >
          <div className="pt-4 lg:sticky lg:top-8">
            <div className="mb-8 flex items-center gap-3 text-xs uppercase tracking-[0.28em] text-[#bed6b9]/80">
              <Waves className="h-4 w-4" />
              no-key underwriting
            </div>
            <h1 className="max-w-[12ch] text-5xl font-medium leading-[0.95] tracking-[-0.06em] text-stone-50 sm:text-7xl">
              A quieter way to read a market.
            </h1>
            <p className="mt-7 max-w-xl text-base leading-8 text-stone-400 sm:text-lg">
              Tune the profile like an appraisal note, then let the valuation curve become the room's main
              object. The estimate still uses local demographics, housing trend history, macro signals, and
              deterministic property multipliers.
            </p>
            <div className="mt-12 max-w-md border-l border-stone-200/10 pl-5">
              <p className="text-xs uppercase tracking-[0.26em] text-stone-500">Active assumption</p>
              <h2 className="mt-3 text-2xl font-medium tracking-tight text-stone-100">{currentProfileLabel}</h2>
              <p className="mt-3 text-sm leading-6 text-stone-500">
                {data?.assumptions.rent_definition ??
                  "Rent will be stated as a monthly estimate for the selected property profile."}
              </p>
            </div>
          </div>

          <form onSubmit={onSubmit} className="zen-surface relative overflow-hidden rounded-[2.5rem] p-5 sm:p-7">
            <div className="absolute -right-24 -top-24 h-72 w-72 rounded-full bg-[#bed6b9]/10 blur-3xl" />
            <div className="relative">
              <div className="flex flex-col gap-5 border-b border-stone-200/10 pb-6 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <p className="text-xs uppercase tracking-[0.28em] text-stone-500">Command panel</p>
                  <h2 className="mt-3 text-3xl font-medium tracking-[-0.04em] text-stone-50">
                    Set the lens, not the dashboard.
                  </h2>
                </div>
                <div className="inline-flex items-center gap-2 self-start rounded-full border border-stone-200/10 px-3 py-1.5 text-xs text-stone-400">
                  <KeyRound className="h-3.5 w-3.5 text-[#bed6b9]" />
                  {data?.demo_mode ? "No key required" : "Live source"}
                </div>
              </div>

              <div className="mt-6 grid gap-5 md:grid-cols-[1.2fr_0.8fr]">
                <label className="relative block">
                  <span className="mb-3 flex items-center gap-2 text-xs uppercase tracking-[0.24em] text-stone-500">
                    <MapPin className="h-3.5 w-3.5" />
                    Market
                  </span>
                  <Search className="pointer-events-none absolute bottom-4 left-4 h-5 w-5 text-stone-500" />
                  <input
                    ref={inputRef}
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    inputMode="numeric"
                    placeholder="Enter zip code"
                    className="w-full rounded-[1.35rem] border border-stone-200/10 bg-[#0c0f0b]/70 py-4 pl-12 pr-4 text-2xl font-light tracking-[-0.03em] text-stone-50 outline-none transition placeholder:text-stone-600 focus:border-[#bed6b9]/45 focus:ring-4 focus:ring-[#bed6b9]/10"
                  />
                </label>

                <label className="block">
                  <span className="mb-3 flex items-center gap-2 text-xs uppercase tracking-[0.24em] text-stone-500">
                    <BedDouble className="h-3.5 w-3.5" />
                    Bedrooms
                  </span>
                  <select
                    value={bedrooms}
                    onChange={(event) => setBedrooms(Number(event.target.value))}
                    className="w-full rounded-[1.35rem] border border-stone-200/10 bg-[#0c0f0b]/70 px-4 py-4 text-lg text-stone-50 outline-none transition focus:border-[#bed6b9]/45 focus:ring-4 focus:ring-[#bed6b9]/10"
                  >
                    {bedroomOptions.map((option) => (
                      <option key={option} value={option}>
                        {option === 0 ? "Studio" : `${option} bedroom${option > 1 ? "s" : ""}`}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <div className="mt-7">
                <span className="mb-1 flex items-center gap-2 text-xs uppercase tracking-[0.24em] text-stone-500">
                  <HomeIcon className="h-3.5 w-3.5" />
                  Property profile
                </span>
                <div className="divide-y divide-stone-200/10">
                  {propertyOptions.map((option) => {
                    const isSelected = propertyType === option.value;
                    return (
                      <button
                        key={option.value}
                        type="button"
                        onClick={() => setPropertyType(option.value)}
                        className={`group flex w-full items-center justify-between gap-5 py-4 text-left transition ${
                          isSelected ? "text-stone-50" : "text-stone-500 hover:text-stone-200"
                        }`}
                      >
                        <span>
                          <span className="block text-base font-medium">{option.label}</span>
                          <span className="mt-1 block text-sm text-stone-500">{option.note}</span>
                        </span>
                        <span
                          className={`h-2.5 w-2.5 rounded-full transition ${
                            isSelected ? "bg-[#bed6b9] shadow-[0_0_24px_rgba(190,214,185,0.55)]" : "bg-stone-700"
                          }`}
                        />
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="mt-7 grid gap-4 border-y border-stone-200/10 py-5 sm:grid-cols-2">
                <div>
                  <p className="text-xs uppercase tracking-[0.22em] text-stone-500">Adjustment</p>
                  <p className="mt-2 text-sm font-medium text-stone-200">{profileMultiplierLabel}</p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-[0.22em] text-stone-500">Evidence</p>
                  <p className="mt-2 text-sm leading-6 text-stone-400">{sourceSummary}</p>
                </div>
              </div>

              <button
                type="submit"
                className="group mt-6 flex w-full items-center justify-between rounded-[1.35rem] bg-stone-100 px-5 py-4 text-sm font-semibold uppercase tracking-[0.22em] text-stone-950 transition hover:bg-[#dbe8d3]"
              >
                Generate forecast
                <Sparkles className="h-4 w-4 transition group-hover:rotate-12" />
              </button>
              {error ? <p className="mt-4 text-sm text-rose-300">{error}</p> : null}
            </div>
          </form>
        </motion.div>

        <section className="mt-12">
          {isLoading || !data ? (
            <div className="zen-chart flex h-[560px] items-center justify-center rounded-[2.75rem]">
              <div className="flex items-center gap-3 text-stone-500">
                <Loader2 className="h-6 w-6 animate-spin" />
                Preparing valuation curve
              </div>
            </div>
          ) : (
            <ForecastChart historical={data.historical} forecast={data.forecast} />
          )}
        </section>

        <section className="mt-8 grid gap-8 lg:grid-cols-[0.72fr_1.28fr] lg:items-start">
          <div className="border-y border-stone-200/10 py-6">
            <div className="flex items-center gap-2 text-[#dbe8d3]">
              <Activity className="h-5 w-5" />
              <h2 className="text-lg font-medium">Market health</h2>
            </div>
            <p className="mt-5 text-7xl font-light tracking-[-0.08em] text-stone-50">
              {data ? Math.round(data.market_health_index) : "--"}
            </p>
            <p className="mt-3 text-sm leading-6 text-stone-500">Affordability, yield, growth, and rate pressure.</p>
          </div>

          <div>
            <div className="mb-4 flex items-center gap-2 text-xs uppercase tracking-[0.24em] text-stone-500">
              <SlidersHorizontal className="h-4 w-4" />
              Market register
            </div>
            <div className="divide-y divide-stone-200/10 border-y border-stone-200/10">
              {isLoading
                ? Array.from({ length: 3 }).map((_, index) => (
                    <div key={index} className="flex h-24 items-center justify-center">
                      <Loader2 className="h-5 w-5 animate-spin text-stone-600" />
                    </div>
                  ))
                : data?.metrics.map((metric, index) => (
                    <MetricCard key={metric.label} metric={metric} index={index} />
                  ))}
            </div>
          </div>
        </section>

        {data ? (
          <section className="mt-12 grid gap-8 border-t border-stone-200/10 pt-8 lg:grid-cols-[0.85fr_1.15fr]">
            <div>
              <div className="flex items-center gap-2 text-stone-200">
                <DatabaseZap className="h-5 w-5 text-[#bed6b9]" />
                <h2 className="text-lg font-semibold">What this rent means</h2>
              </div>
              <p className="mt-5 text-sm leading-7 text-stone-400">{data.assumptions.source_explanation}</p>
              <p className="mt-4 text-sm leading-7 text-stone-500">{data.assumptions.profile_adjustment}</p>
            </div>

            <div>
              <div className="flex items-center gap-2 text-stone-200">
                <TrendingUp className="h-5 w-5 text-[#bed6b9]" />
                <h2 className="text-lg font-semibold">Correlation basis</h2>
              </div>
              <div className="mt-5 columns-1 gap-8 sm:columns-2">
                {data.assumptions.correlation_basis.map((item) => (
                  <p key={item} className="mb-4 break-inside-avoid border-l border-stone-200/10 pl-4 text-sm leading-7 text-stone-400">
                    {item}
                  </p>
                ))}
              </div>
            </div>
          </section>
        ) : null}
      </section>
    </main>
  );
}

export type TrajectoryPoint = {
  timestamp: string;
  home_value: number;
  rent: number;
  lower_bound?: number | null;
  upper_bound?: number | null;
  kind: "historical" | "forecast";
};

export type MetricCard = {
  label: string;
  value: string;
  change: string;
  sentiment: "positive" | "neutral" | "negative";
};

export type PropertyType = "single_family" | "condo" | "townhouse" | "multifamily";

export type PropertyProfile = {
  property_type: PropertyType;
  property_type_label: string;
  bedrooms: number;
  baseline_bedrooms: number;
  value_multiplier: number;
  rent_multiplier: number;
  description: string;
};

export type AssumptionMetadata = {
  rent_definition: string;
  value_definition: string;
  source_explanation: string;
  correlation_basis: string[];
  profile_adjustment: string;
};

export type PredictionResponse = {
  zip_code: string;
  generated_at: string;
  demo_mode: boolean;
  data_sources: Record<string, string>;
  property_profile: PropertyProfile;
  assumptions: AssumptionMetadata;
  metrics: MetricCard[];
  historical: TrajectoryPoint[];
  forecast: TrajectoryPoint[];
  market_health_index: number;
};

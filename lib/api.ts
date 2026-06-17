import type { PredictionResponse, PropertyType } from "@/lib/types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export async function fetchPrediction(
  zipCode: string,
  propertyType: PropertyType = "single_family",
  bedrooms = 3,
): Promise<PredictionResponse> {
  const params = new URLSearchParams({
    zip_code: zipCode,
    property_type: propertyType,
    bedrooms: String(bedrooms),
  });

  const response = await fetch(`${API_BASE_URL}/api/predict?${params.toString()}`, {
    cache: "no-store",
  });

  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Prediction request failed with ${response.status}`);
  }

  return response.json();
}

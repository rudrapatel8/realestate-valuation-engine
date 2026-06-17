from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from data_ingestion import ingest_zip_code, normalize_zip_code


PropertyType = Literal["single_family", "condo", "townhouse", "multifamily"]


PROPERTY_SEGMENTS: dict[PropertyType, dict[str, float | str]] = {
    "single_family": {
        "label": "Single-family home",
        "value_multiplier": 1.0,
        "rent_multiplier": 1.0,
    },
    "condo": {
        "label": "Condo",
        "value_multiplier": 0.72,
        "rent_multiplier": 0.82,
    },
    "townhouse": {
        "label": "Townhouse",
        "value_multiplier": 0.86,
        "rent_multiplier": 0.92,
    },
    "multifamily": {
        "label": "Small multifamily",
        "value_multiplier": 1.38,
        "rent_multiplier": 1.62,
    },
}


class TrajectoryPoint(BaseModel):
    timestamp: str
    home_value: float
    rent: float
    lower_bound: float | None = None
    upper_bound: float | None = None
    kind: str = Field(pattern="^(historical|forecast)$")


class MetricCard(BaseModel):
    label: str
    value: str
    change: str
    sentiment: str = Field(pattern="^(positive|neutral|negative)$")


class PropertyProfile(BaseModel):
    property_type: PropertyType
    property_type_label: str
    bedrooms: int
    baseline_bedrooms: int
    value_multiplier: float
    rent_multiplier: float
    description: str


class AssumptionMetadata(BaseModel):
    rent_definition: str
    value_definition: str
    source_explanation: str
    correlation_basis: list[str]
    profile_adjustment: str


class PredictionResponse(BaseModel):
    zip_code: str
    generated_at: str
    demo_mode: bool
    data_sources: dict[str, str]
    property_profile: PropertyProfile
    assumptions: AssumptionMetadata
    metrics: list[MetricCard]
    historical: list[TrajectoryPoint]
    forecast: list[TrajectoryPoint]
    market_health_index: float


app = FastAPI(
    title="Hyper-Local Real Estate Valuation Engine",
    description="No-key local demo API for zip-code valuation and rent-yield forecasts.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/predict", response_model=PredictionResponse)
def predict(
    zip_code: str = Query("08873", min_length=5, max_length=10),
    property_type: PropertyType = Query("single_family"),
    bedrooms: int = Query(3, ge=0, le=8),
) -> PredictionResponse:
    try:
        normalized_zip = normalize_zip_code(zip_code)
        frame = ingest_zip_code(normalized_zip)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if frame.empty:
        raise HTTPException(status_code=404, detail=f"No data available for zip code {zip_code}")

    frame = frame.copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    frame = frame.sort_values("timestamp").reset_index(drop=True)

    property_profile = build_property_profile(property_type, bedrooms)
    segmented_frame = apply_property_profile(frame, property_profile)

    historical = build_historical_points(segmented_frame)
    forecast = build_forecast_points(segmented_frame)
    metrics = build_metrics(segmented_frame, forecast, property_profile)

    data_sources = {
        "housing": source_label(frame.get("housing_source")),
        "demographics": source_label(frame.get("demographic_source")),
        "macro": "development_fallback" if not uses_live_macro(frame) else "fred",
        "property_profile": "deterministic_segment_multiplier",
    }

    return PredictionResponse(
        zip_code=normalized_zip,
        generated_at=datetime.utcnow().isoformat(timespec="seconds") + "Z",
        demo_mode=any(value == "development_fallback" for value in data_sources.values()),
        data_sources=data_sources,
        property_profile=property_profile,
        assumptions=build_assumption_metadata(property_profile),
        metrics=metrics,
        historical=historical,
        forecast=forecast,
        market_health_index=calculate_market_health(segmented_frame, forecast),
    )


def build_property_profile(property_type: PropertyType, bedrooms: int) -> PropertyProfile:
    segment = PROPERTY_SEGMENTS[property_type]
    bedroom_delta = bedrooms - 3
    value_multiplier = float(segment["value_multiplier"]) * (1 + bedroom_delta * 0.085)
    rent_multiplier = float(segment["rent_multiplier"]) * (1 + bedroom_delta * 0.115)
    value_multiplier = clamp(value_multiplier, 0.42, 2.25)
    rent_multiplier = clamp(rent_multiplier, 0.38, 2.8)
    label = str(segment["label"])
    bedroom_label = "Studio" if bedrooms == 0 else f"{bedrooms}-bedroom"

    return PropertyProfile(
        property_type=property_type,
        property_type_label=label,
        bedrooms=bedrooms,
        baseline_bedrooms=3,
        value_multiplier=round(value_multiplier, 3),
        rent_multiplier=round(rent_multiplier, 3),
        description=f"{bedroom_label} {label.lower()} benchmark",
    )


def apply_property_profile(frame: pd.DataFrame, profile: PropertyProfile) -> pd.DataFrame:
    segmented = frame.copy()
    segmented["median_home_price"] = segmented["median_home_price"].astype(float) * profile.value_multiplier
    segmented["median_rent"] = segmented["median_rent"].astype(float) * profile.rent_multiplier
    return segmented


def build_assumption_metadata(profile: PropertyProfile) -> AssumptionMetadata:
    return AssumptionMetadata(
        rent_definition=(
            f"Estimated monthly asking rent for a {profile.description}, adjusted from zip-level "
            "median gross rent and marketplace trend data when live providers are configured."
        ),
        value_definition=(
            f"Estimated market value for a {profile.description}, adjusted from zip-level median home "
            "value and synthetic or live housing trend observations."
        ),
        source_explanation=(
            "No-key demo forecasts are deterministic and correlate zip-level Census demographics, "
            "a synthetic housing trend panel, macro fallback rates, and selected property profile multipliers. "
            "Live RapidAPI/FRED/Census inputs are still used automatically when configured."
        ),
        correlation_basis=[
            "Zip-level Census income, rent, home value, population, and age context",
            "Synthetic or live monthly housing price and rent trend history",
            "Mortgage, unemployment, inflation, and national price-index macro signals",
            "Selected property type and bedroom multipliers versus a 3-bedroom single-family baseline",
        ],
        profile_adjustment=(
            f"Applied {profile.value_multiplier:.2f}x value and {profile.rent_multiplier:.2f}x rent "
            f"multipliers for {profile.description}."
        ),
    )


def build_historical_points(frame: pd.DataFrame) -> list[TrajectoryPoint]:
    tail = frame.tail(84)
    points: list[TrajectoryPoint] = []
    for row in tail.to_dict(orient="records"):
        points.append(
            TrajectoryPoint(
                timestamp=pd.Timestamp(row["timestamp"]).date().isoformat(),
                home_value=round_float(row["median_home_price"]),
                rent=round_float(row["median_rent"]),
                kind="historical",
            )
        )
    return points


def build_forecast_points(frame: pd.DataFrame, horizon_months: int = 60) -> list[TrajectoryPoint]:
    clean = frame.dropna(subset=["median_home_price", "median_rent"]).copy()
    if len(clean) < 12:
        raise HTTPException(status_code=422, detail="At least 12 months of housing data are required")

    price_series = clean["median_home_price"].astype(float).to_numpy()
    rent_series = clean["median_rent"].astype(float).to_numpy()
    x = np.arange(len(clean))

    price_slope, price_intercept = np.polyfit(x, np.log(price_series), 1)
    rent_slope, rent_intercept = np.polyfit(x, np.log(rent_series), 1)

    macro_adjustment = calculate_macro_adjustment(clean)
    local_adjustment = calculate_local_adjustment(clean)
    price_monthly_growth = clamp(price_slope + macro_adjustment + local_adjustment, -0.004, 0.012)
    rent_monthly_growth = clamp(rent_slope + (local_adjustment * 0.55), -0.002, 0.01)

    residual_volatility = float(np.std(np.diff(np.log(price_series[-36:])))) if len(price_series) > 36 else 0.012
    residual_volatility = clamp(residual_volatility, 0.006, 0.03)

    last_timestamp = pd.Timestamp(clean["timestamp"].iloc[-1])
    last_price = float(price_series[-1])
    last_rent = float(rent_series[-1])
    points: list[TrajectoryPoint] = []

    for month in range(1, horizon_months + 1):
        timestamp = last_timestamp + pd.offsets.MonthEnd(month)
        seasonal = 1 + 0.012 * math.sin((timestamp.month / 12) * 2 * math.pi)
        price = last_price * math.exp(price_monthly_growth * month) * seasonal
        rent = last_rent * math.exp(rent_monthly_growth * month)
        interval = 1.65 * residual_volatility * math.sqrt(month)

        points.append(
            TrajectoryPoint(
                timestamp=timestamp.date().isoformat(),
                home_value=round(price, 2),
                rent=round(rent, 2),
                lower_bound=round(price * math.exp(-interval), 2),
                upper_bound=round(price * math.exp(interval), 2),
                kind="forecast",
            )
        )
    return points


def build_metrics(
    frame: pd.DataFrame,
    forecast: list[TrajectoryPoint],
    profile: PropertyProfile,
) -> list[MetricCard]:
    current_price = float(frame["median_home_price"].dropna().iloc[-1])
    current_rent = float(frame["median_rent"].dropna().iloc[-1])
    future_price = forecast[-1].home_value
    future_rent = forecast[-1].rent

    roi = ((future_price - current_price) / current_price) * 100
    current_yield = (current_rent * 12 / current_price) * 100
    future_yield = (future_rent * 12 / future_price) * 100
    health = calculate_market_health(frame, forecast)

    return [
        MetricCard(
            label="5-Year Projected ROI",
            value=f"{roi:.1f}%",
            change=f"{roi / 5:.1f}% annualized",
            sentiment="positive" if roi >= 0 else "negative",
        ),
        MetricCard(
            label=f"5-Year {profile.property_type_label} Rent",
            value=f"${future_rent:,.0f}",
            change=f"{future_yield:.2f}% future gross yield",
            sentiment="positive" if future_yield >= current_yield else "neutral",
        ),
        MetricCard(
            label="Market Health Index",
            value=f"{health:.0f}/100",
            change="Local affordability + macro pressure",
            sentiment="positive" if health >= 70 else "neutral" if health >= 45 else "negative",
        ),
    ]


def calculate_macro_adjustment(frame: pd.DataFrame) -> float:
    mortgage = float(frame["mortgage_30y_rate"].dropna().iloc[-1])
    unemployment = float(frame["unemployment_rate"].dropna().iloc[-1])
    rate_drag = -max(0, mortgage - 5.0) / 10_000
    labor_drag = -max(0, unemployment - 5.0) / 20_000
    return rate_drag + labor_drag


def calculate_local_adjustment(frame: pd.DataFrame) -> float:
    latest = frame.iloc[-1]
    income = float(latest.get("median_household_income") or 90_000)
    price = float(latest.get("median_home_price") or latest.get("median_home_value") or 400_000)
    rent = float(latest.get("median_rent") or latest.get("median_gross_rent") or 2_000)

    affordability = income / max(price, 1)
    rent_yield = (rent * 12) / max(price, 1)
    return clamp((affordability - 0.22) / 1_000 + (rent_yield - 0.045) / 120, -0.0015, 0.002)


def calculate_market_health(frame: pd.DataFrame, forecast: list[TrajectoryPoint]) -> float:
    latest = frame.iloc[-1]
    price = float(latest.get("median_home_price") or latest.get("median_home_value") or 400_000)
    rent = float(latest.get("median_rent") or latest.get("median_gross_rent") or 2_000)
    income = float(latest.get("median_household_income") or 90_000)
    mortgage = float(latest.get("mortgage_30y_rate") or 6.0)

    affordability_score = clamp((income / price) * 240, 0, 45)
    yield_score = clamp(((rent * 12) / price) * 600, 0, 30)
    growth_score = clamp(((forecast[-1].home_value / price) - 1) * 80, 0, 20)
    rate_penalty = clamp((mortgage - 4.5) * 3, 0, 12)
    return round(clamp(affordability_score + yield_score + growth_score + 15 - rate_penalty, 0, 100), 1)


def source_label(series: Any) -> str:
    if series is None:
        return "development_fallback"
    values = pd.Series(series).dropna().astype(str).unique()
    if len(values) == 0:
        return "development_fallback"
    return str(values[-1])


def uses_live_macro(frame: pd.DataFrame) -> bool:
    # The fallback macro generator fills a complete smooth synthetic panel.
    return frame[["mortgage_30y_rate", "fed_funds_rate", "unemployment_rate"]].isna().any().any()


def round_float(value: Any) -> float:
    if value is None or pd.isna(value):
        return 0.0
    return round(float(value), 2)


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))

"""
Phase 1 data fusion and API orchestration for the Hyper-Local Real Estate
Valuation Engine.

This script fetches and normalizes:
  1. FRED macroeconomic time-series data.
  2. US Census ACS zip-level demographic data.
  3. RapidAPI-backed real estate marketplace data.

It then aligns all sources into a monthly Pandas DataFrame keyed by timestamp.

Default smoke test:
    python data_ingestion.py --zip 08873
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlencode

import numpy as np
import pandas as pd
import requests
from requests import Response
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional developer convenience
    load_dotenv = None


PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
PROCESSED_DIR = DATA_DIR / "processed"
DEFAULT_CACHE_PATH = CACHE_DIR / "api_cache.sqlite"

DEFAULT_ZIP_CODE = "08873"
DEFAULT_START_DATE = "2015-01-01"
DEFAULT_TIMEOUT_SECONDS = 20
DEFAULT_MAX_RETRIES = 4

FRED_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"
CENSUS_ACS_BASE_URL = "https://api.census.gov/data/{year}/acs/acs5"

FRED_SERIES = {
    "mortgage_30y_rate": "MORTGAGE30US",
    "fed_funds_rate": "FEDFUNDS",
    "unemployment_rate": "UNRATE",
    "consumer_price_index": "CPIAUCSL",
    "case_shiller_us_home_price_index": "CSUSHPINSA",
}

CENSUS_VARIABLES = {
    "name": "NAME",
    "population": "B01003_001E",
    "median_household_income": "B19013_001E",
    "median_home_value": "B25077_001E",
    "median_gross_rent": "B25064_001E",
    "median_age": "B01002_001E",
}


@dataclass(frozen=True)
class CacheEntry:
    payload: dict[str, Any] | list[Any]
    status_code: int | None
    created_at: datetime
    expires_at: datetime

    @property
    def is_fresh(self) -> bool:
        return self.expires_at > utc_now()


@dataclass(frozen=True)
class IngestionConfig:
    fred_api_key: str | None
    census_api_key: str | None
    rapidapi_key: str | None
    rapidapi_host: str | None
    rapidapi_real_estate_url: str | None
    cache_path: Path
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    max_retries: int = DEFAULT_MAX_RETRIES
    allow_development_fallback: bool = True

    @classmethod
    def from_environment(cls, cache_path: Path = DEFAULT_CACHE_PATH) -> "IngestionConfig":
        if load_dotenv is not None:
            load_dotenv(PROJECT_ROOT / ".env")

        configured_cache_path = Path(os.getenv("API_CACHE_PATH", str(cache_path)))
        if not configured_cache_path.is_absolute():
            configured_cache_path = PROJECT_ROOT / configured_cache_path

        return cls(
            fred_api_key=os.getenv("FRED_API_KEY"),
            census_api_key=os.getenv("CENSUS_API_KEY"),
            rapidapi_key=os.getenv("RAPIDAPI_KEY"),
            rapidapi_host=os.getenv("RAPIDAPI_HOST"),
            rapidapi_real_estate_url=os.getenv("RAPIDAPI_REAL_ESTATE_URL"),
            cache_path=configured_cache_path,
            timeout_seconds=int(os.getenv("HTTP_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)),
            max_retries=int(os.getenv("HTTP_MAX_RETRIES", DEFAULT_MAX_RETRIES)),
            allow_development_fallback=os.getenv("ALLOW_DEVELOPMENT_FALLBACK", "true").lower()
            in {"1", "true", "yes", "y"},
        )


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def current_month_end() -> pd.Timestamp:
    return pd.Timestamp.now().to_period("M").to_timestamp("M")


def normalize_zip_code(zip_code: str) -> str:
    cleaned = "".join(ch for ch in zip_code if ch.isdigit())
    if len(cleaned) != 5:
        raise ValueError(f"Expected a 5-digit US zip code, received: {zip_code!r}")
    return cleaned


def stable_cache_key(namespace: str, url: str, params: dict[str, Any] | None) -> str:
    encoded = urlencode(sorted((params or {}).items()), doseq=True)
    raw = f"{namespace}:{url}?{encoded}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


class SQLiteApiCache:
    """Small raw-response cache used to avoid repeated API hits and survive rate limits."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{path}", future=True)
        self._initialize(self.engine)

    @staticmethod
    def _initialize(engine: Engine) -> None:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS api_cache (
                        cache_key TEXT PRIMARY KEY,
                        namespace TEXT NOT NULL,
                        url TEXT NOT NULL,
                        params_json TEXT NOT NULL,
                        status_code INTEGER,
                        response_body TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE INDEX IF NOT EXISTS idx_api_cache_namespace
                    ON api_cache(namespace)
                    """
                )
            )

    def get(self, cache_key: str, fresh_only: bool = True) -> CacheEntry | None:
        with self.engine.begin() as conn:
            row = (
                conn.execute(
                    text(
                        """
                        SELECT status_code, response_body, created_at, expires_at
                        FROM api_cache
                        WHERE cache_key = :cache_key
                        """
                    ),
                    {"cache_key": cache_key},
                )
                .mappings()
                .first()
            )

        if row is None:
            return None

        entry = CacheEntry(
            payload=json.loads(row["response_body"]),
            status_code=row["status_code"],
            created_at=parse_datetime(row["created_at"]),
            expires_at=parse_datetime(row["expires_at"]),
        )
        if fresh_only and not entry.is_fresh:
            return None
        return entry

    def set(
        self,
        *,
        cache_key: str,
        namespace: str,
        url: str,
        params: dict[str, Any] | None,
        payload: dict[str, Any] | list[Any],
        status_code: int | None,
        ttl: timedelta,
    ) -> None:
        created_at = utc_now()
        expires_at = created_at + ttl
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO api_cache (
                        cache_key,
                        namespace,
                        url,
                        params_json,
                        status_code,
                        response_body,
                        created_at,
                        expires_at
                    )
                    VALUES (
                        :cache_key,
                        :namespace,
                        :url,
                        :params_json,
                        :status_code,
                        :response_body,
                        :created_at,
                        :expires_at
                    )
                    ON CONFLICT(cache_key) DO UPDATE SET
                        status_code = excluded.status_code,
                        response_body = excluded.response_body,
                        created_at = excluded.created_at,
                        expires_at = excluded.expires_at
                    """
                ),
                {
                    "cache_key": cache_key,
                    "namespace": namespace,
                    "url": url,
                    "params_json": json.dumps(params or {}, sort_keys=True),
                    "status_code": status_code,
                    "response_body": json.dumps(payload),
                    "created_at": created_at.isoformat(),
                    "expires_at": expires_at.isoformat(),
                },
            )


class ResilientHttpClient:
    def __init__(self, config: IngestionConfig, cache: SQLiteApiCache) -> None:
        self.config = config
        self.cache = cache
        self.session = requests.Session()

    def get_json(
        self,
        *,
        namespace: str,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        ttl: timedelta,
    ) -> dict[str, Any] | list[Any]:
        cache_key = stable_cache_key(namespace, url, params)
        cached = self.cache.get(cache_key, fresh_only=True)
        if cached is not None:
            logging.info("cache hit: %s", namespace)
            return cached.payload

        stale = self.cache.get(cache_key, fresh_only=False)
        last_error: Exception | None = None

        for attempt in range(self.config.max_retries + 1):
            try:
                response = self.session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self.config.timeout_seconds,
                )
                self._raise_for_retryable_status(response)
                payload = response.json()
                self.cache.set(
                    cache_key=cache_key,
                    namespace=namespace,
                    url=url,
                    params=params,
                    payload=payload,
                    status_code=response.status_code,
                    ttl=ttl,
                )
                return payload
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt >= self.config.max_retries:
                    break
                sleep_seconds = self._backoff_seconds(attempt)
                logging.warning(
                    "request failed for %s; retrying in %.2fs (%s)",
                    namespace,
                    sleep_seconds,
                    exc,
                )
                time.sleep(sleep_seconds)

        if stale is not None:
            logging.warning("using stale cache for %s after API failure", namespace)
            return stale.payload

        raise RuntimeError(f"Failed to fetch {namespace}: {last_error}") from last_error

    @staticmethod
    def _raise_for_retryable_status(response: Response) -> None:
        if response.status_code in {408, 409, 425, 429} or response.status_code >= 500:
            response.raise_for_status()
        if response.status_code >= 400:
            response.raise_for_status()

    @staticmethod
    def _backoff_seconds(attempt: int) -> float:
        base = min(2**attempt, 16)
        jitter = random.uniform(0.1, 0.9)
        return base + jitter


class FredClient:
    def __init__(self, http: ResilientHttpClient, config: IngestionConfig) -> None:
        self.http = http
        self.config = config

    def fetch_macro_frame(self, start_date: str) -> pd.DataFrame:
        if not self.config.fred_api_key and self.config.allow_development_fallback:
            logging.warning("FRED_API_KEY is missing; using deterministic macro fallback")
            return build_development_macro_frame(start_date)

        frames = []
        for column_name, series_id in FRED_SERIES.items():
            try:
                frames.append(self._fetch_series(series_id, column_name, start_date))
            except Exception as exc:
                if not self.config.allow_development_fallback:
                    raise
                logging.warning("FRED fetch failed for %s; using macro fallback: %s", series_id, exc)
                return build_development_macro_frame(start_date)

        macro = frames[0]
        for frame in frames[1:]:
            macro = macro.merge(frame, on="timestamp", how="outer")

        return macro.sort_values("timestamp").reset_index(drop=True)

    def _fetch_series(self, series_id: str, column_name: str, start_date: str) -> pd.DataFrame:
        params = {
            "series_id": series_id,
            "file_type": "json",
            "observation_start": start_date,
        }
        if self.config.fred_api_key:
            params["api_key"] = self.config.fred_api_key

        payload = self.http.get_json(
            namespace=f"fred:{series_id}",
            url=FRED_BASE_URL,
            params=params,
            ttl=timedelta(hours=12),
        )
        observations = payload.get("observations", []) if isinstance(payload, dict) else []
        frame = pd.DataFrame(observations)

        if frame.empty:
            return pd.DataFrame(columns=["timestamp", column_name])

        frame["timestamp"] = pd.to_datetime(frame["date"]).dt.to_period("M").dt.to_timestamp("M")
        frame[column_name] = pd.to_numeric(frame["value"].replace(".", np.nan), errors="coerce")
        return (
            frame[["timestamp", column_name]]
            .groupby("timestamp", as_index=False)
            .mean(numeric_only=True)
        )


class CensusClient:
    def __init__(self, http: ResilientHttpClient, config: IngestionConfig) -> None:
        self.http = http
        self.config = config

    def fetch_demographics(self, zip_code: str) -> dict[str, Any]:
        if not self.config.census_api_key and self.config.allow_development_fallback:
            logging.warning("CENSUS_API_KEY is missing; using deterministic demographics fallback")
            return build_development_demographics(zip_code)

        latest_supported_years = [2023, 2022, 2021, 2020]
        variable_query = ",".join(CENSUS_VARIABLES.values())

        for year in latest_supported_years:
            url = CENSUS_ACS_BASE_URL.format(year=year)
            params = {
                "get": variable_query,
                "for": f"zip code tabulation area:{zip_code}",
            }
            if self.config.census_api_key:
                params["key"] = self.config.census_api_key

            try:
                payload = self.http.get_json(
                    namespace=f"census_acs:{year}:{zip_code}",
                    url=url,
                    params=params,
                    ttl=timedelta(days=30),
                )
                parsed = self._parse_acs_payload(payload, zip_code, year)
                if parsed:
                    return parsed
            except Exception as exc:  # continue across ACS vintages
                logging.warning("Census ACS %s fetch failed for %s: %s", year, zip_code, exc)

        if self.config.allow_development_fallback:
            logging.warning("using deterministic development demographics fallback for %s", zip_code)
            return build_development_demographics(zip_code)

        raise RuntimeError(f"Could not fetch Census ACS demographics for zip code {zip_code}")

    @staticmethod
    def _parse_acs_payload(
        payload: dict[str, Any] | list[Any],
        zip_code: str,
        year: int,
    ) -> dict[str, Any] | None:
        if not isinstance(payload, list) or len(payload) < 2:
            return None

        headers = payload[0]
        values = payload[1]
        raw = dict(zip(headers, values))

        parsed: dict[str, Any] = {
            "zip_code": zip_code,
            "census_year": year,
            "census_name": raw.get(CENSUS_VARIABLES["name"]),
            "demographic_source": "us_census_acs5",
        }
        for output_name, census_variable in CENSUS_VARIABLES.items():
            if output_name == "name":
                continue
            parsed[output_name] = coerce_numeric(raw.get(census_variable))

        return parsed


class RapidRealEstateClient:
    """
    Adapter for provider-specific RapidAPI real estate endpoints.

    Configure with:
      RAPIDAPI_REAL_ESTATE_URL=https://...
      RAPIDAPI_HOST=...
      RAPIDAPI_KEY=...

    The normalizer accepts common listing, trend, and market-history shapes.
    """

    def __init__(self, http: ResilientHttpClient, config: IngestionConfig) -> None:
        self.http = http
        self.config = config

    def fetch_housing_frame(
        self,
        zip_code: str,
        start_date: str,
        demographics: dict[str, Any],
    ) -> pd.DataFrame:
        if self._has_live_configuration():
            try:
                return self._fetch_live_housing_frame(zip_code)
            except Exception as exc:
                logging.warning("RapidAPI real estate fetch failed for %s: %s", zip_code, exc)
                if not self.config.allow_development_fallback:
                    raise

        if not self.config.allow_development_fallback:
            raise RuntimeError(
                "RapidAPI configuration is missing. Set RAPIDAPI_KEY, RAPIDAPI_HOST, "
                "and RAPIDAPI_REAL_ESTATE_URL or enable development fallback."
            )

        logging.warning("using deterministic development housing fallback for %s", zip_code)
        return build_development_housing_frame(zip_code, start_date, demographics)

    def _has_live_configuration(self) -> bool:
        return bool(
            self.config.rapidapi_key
            and self.config.rapidapi_host
            and self.config.rapidapi_real_estate_url
        )

    def _fetch_live_housing_frame(self, zip_code: str) -> pd.DataFrame:
        assert self.config.rapidapi_real_estate_url is not None
        assert self.config.rapidapi_host is not None
        assert self.config.rapidapi_key is not None

        params = {
            "zip_code": zip_code,
            "zipcode": zip_code,
            "postal_code": zip_code,
            "location": zip_code,
        }
        headers = {
            "X-RapidAPI-Key": self.config.rapidapi_key,
            "X-RapidAPI-Host": self.config.rapidapi_host,
        }

        payload = self.http.get_json(
            namespace=f"rapidapi_real_estate:{zip_code}",
            url=self.config.rapidapi_real_estate_url,
            params=params,
            headers=headers,
            ttl=timedelta(hours=6),
        )
        frame = normalize_housing_payload(payload)
        if frame.empty:
            raise RuntimeError("RapidAPI response did not contain recognizable housing records")
        return frame


def coerce_numeric(value: Any) -> float | None:
    if isinstance(value, (dict, list, tuple, set)):
        return None
    if value in {None, "", "null", "None", "-", "(X)"}:
        return None
    number = pd.to_numeric(value, errors="coerce")
    if pd.isna(number):
        return None
    return float(number)


def normalize_housing_payload(payload: dict[str, Any] | list[Any]) -> pd.DataFrame:
    records = list(iter_candidate_records(payload))
    normalized = []
    for record in records:
        timestamp = first_present(record, ["timestamp", "date", "month", "period", "listingDate", "sold_date"])
        normalized.append(
            {
                "timestamp": normalize_month_end(timestamp),
                "median_home_price": first_numeric(
                    record,
                    [
                        "median_home_price",
                        "medianPrice",
                        "median_listing_price",
                        "listPrice",
                        "price",
                        "home_value",
                    ],
                ),
                "median_rent": first_numeric(
                    record,
                    ["median_rent", "medianRent", "rent", "rentEstimate", "monthly_rent"],
                ),
                "active_listings": first_numeric(
                    record,
                    ["active_listings", "inventory", "listing_count", "totalListingCount"],
                ),
                "days_on_market": first_numeric(
                    record,
                    ["days_on_market", "median_days_on_market", "daysOnMarket"],
                ),
                "housing_source": "rapidapi_real_estate",
            }
        )

    frame = pd.DataFrame(normalized)
    if frame.empty:
        return pd.DataFrame(
            columns=[
                "timestamp",
                "median_home_price",
                "median_rent",
                "active_listings",
                "days_on_market",
                "housing_source",
            ]
        )

    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    numeric_columns = ["median_home_price", "median_rent", "active_listings", "days_on_market"]
    for column in numeric_columns:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    grouped = (
        frame.groupby("timestamp", as_index=False)
        .agg(
            median_home_price=("median_home_price", "median"),
            median_rent=("median_rent", "median"),
            active_listings=("active_listings", "median"),
            days_on_market=("days_on_market", "median"),
            housing_observation_count=("timestamp", "size"),
        )
        .sort_values("timestamp")
    )
    grouped["housing_source"] = "rapidapi_real_estate"
    return grouped


def iter_candidate_records(payload: Any) -> Iterable[dict[str, Any]]:
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                yield item
        return

    if not isinstance(payload, dict):
        return

    if looks_like_record(payload):
        yield payload

    candidate_keys = [
        "data",
        "results",
        "properties",
        "listings",
        "homes",
        "history",
        "market_trends",
        "monthly",
    ]
    for key in candidate_keys:
        value = payload.get(key)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield item
        elif isinstance(value, dict):
            yield from iter_candidate_records(value)


def looks_like_record(value: dict[str, Any]) -> bool:
    known_keys = {
        "median_home_price",
        "medianPrice",
        "median_listing_price",
        "listPrice",
        "price",
        "median_rent",
        "medianRent",
        "rent",
        "inventory",
        "date",
        "month",
    }
    return bool(known_keys.intersection(value.keys()))


def first_present(record: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        value = record.get(key)
        if value is not None and value != "":
            return value
    return None


def first_numeric(record: dict[str, Any], keys: list[str]) -> float | None:
    for key in keys:
        value = coerce_numeric(record.get(key))
        if value is not None:
            return value
    return None


def normalize_month_end(value: Any) -> pd.Timestamp:
    if value in {None, ""}:
        return current_month_end()
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return current_month_end()
    return parsed.to_period("M").to_timestamp("M")


def build_development_housing_frame(
    zip_code: str,
    start_date: str,
    demographics: dict[str, Any],
) -> pd.DataFrame:
    """
    Deterministic local fixture for development runs without marketplace API keys.

    It is deliberately marked with housing_source=development_fallback so model
    training can reject it later if real marketplace data has not been supplied.
    """

    start = pd.Timestamp(start_date).to_period("M").to_timestamp("M")
    end = current_month_end()
    timestamps = pd.date_range(start=start, end=end, freq="ME")

    seed = int(hashlib.sha256(zip_code.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)

    median_home_value = demographics.get("median_home_value") or 425_000
    median_rent = demographics.get("median_gross_rent") or 2_250
    annual_appreciation = 0.035 + (seed % 40) / 10_000
    monthly_appreciation = (1 + annual_appreciation) ** (1 / 12) - 1

    rows = []
    for month_index, timestamp in enumerate(timestamps):
        seasonality = 1 + 0.018 * np.sin((month_index % 12) / 12 * 2 * np.pi)
        market_noise = rng.normal(0, 0.006)
        price = median_home_value * ((1 + monthly_appreciation) ** month_index) * seasonality
        rent = median_rent * ((1 + monthly_appreciation * 0.65) ** month_index) * (
            1 + market_noise
        )
        rows.append(
            {
                "timestamp": timestamp,
                "median_home_price": round(float(price), 2),
                "median_rent": round(float(rent), 2),
                "active_listings": int(80 + 25 * np.sin(month_index / 6) + rng.integers(-8, 9)),
                "days_on_market": round(float(34 + 8 * np.cos(month_index / 7) + rng.normal(0, 2)), 1),
                "housing_observation_count": 0,
                "housing_source": "development_fallback",
            }
        )

    return pd.DataFrame(rows)


def build_development_macro_frame(start_date: str) -> pd.DataFrame:
    start = pd.Timestamp(start_date).to_period("M").to_timestamp("M")
    end = current_month_end()
    timestamps = pd.date_range(start=start, end=end, freq="ME")

    rows = []
    for month_index, timestamp in enumerate(timestamps):
        cycle = np.sin(month_index / 18)
        rows.append(
            {
                "timestamp": timestamp,
                "mortgage_30y_rate": round(float(4.25 + 1.35 * cycle), 3),
                "fed_funds_rate": round(float(max(0.05, 2.25 + 1.8 * np.sin(month_index / 22))), 3),
                "unemployment_rate": round(float(4.6 + 0.9 * np.cos(month_index / 20)), 3),
                "consumer_price_index": round(float(238 + month_index * 0.42), 3),
                "case_shiller_us_home_price_index": round(float(170 + month_index * 1.15), 3),
            }
        )
    return pd.DataFrame(rows)


def build_development_demographics(zip_code: str) -> dict[str, Any]:
    seed = int(hashlib.sha256(zip_code.encode("utf-8")).hexdigest()[:8], 16)
    if zip_code == DEFAULT_ZIP_CODE:
        return {
            "zip_code": zip_code,
            "census_year": 2023,
            "census_name": "ZCTA5 08873",
            "population": 56_000,
            "median_household_income": 108_000,
            "median_home_value": 455_000,
            "median_gross_rent": 2_180,
            "median_age": 39.8,
            "demographic_source": "development_fallback",
        }

    return {
        "zip_code": zip_code,
        "census_year": 2023,
        "census_name": f"ZCTA5 {zip_code}",
        "population": 8_000 + seed % 80_000,
        "median_household_income": 55_000 + seed % 90_000,
        "median_home_value": 180_000 + seed % 650_000,
        "median_gross_rent": 1_100 + seed % 2_400,
        "median_age": 31 + (seed % 180) / 10,
        "demographic_source": "development_fallback",
    }


def fuse_sources(
    *,
    zip_code: str,
    macro_frame: pd.DataFrame,
    demographics: dict[str, Any],
    housing_frame: pd.DataFrame,
    start_date: str,
) -> pd.DataFrame:
    start = pd.Timestamp(start_date).to_period("M").to_timestamp("M")
    latest_candidates = [
        macro_frame["timestamp"].max() if not macro_frame.empty else pd.NaT,
        housing_frame["timestamp"].max() if not housing_frame.empty else pd.NaT,
        current_month_end(),
    ]
    end = max(candidate for candidate in latest_candidates if pd.notna(candidate))
    timeline = pd.DataFrame({"timestamp": pd.date_range(start=start, end=end, freq="ME")})

    fused = timeline.merge(macro_frame, on="timestamp", how="left")
    fused = fused.merge(housing_frame, on="timestamp", how="left")

    for key, value in demographics.items():
        fused[key] = value

    fused["zip_code"] = zip_code
    fused["timestamp"] = pd.to_datetime(fused["timestamp"]).dt.tz_localize(None)
    fused = fused.sort_values("timestamp").reset_index(drop=True)

    ordered_columns = [
        "timestamp",
        "zip_code",
        "median_home_price",
        "median_rent",
        "active_listings",
        "days_on_market",
        "housing_observation_count",
        "mortgage_30y_rate",
        "fed_funds_rate",
        "unemployment_rate",
        "consumer_price_index",
        "case_shiller_us_home_price_index",
        "population",
        "median_household_income",
        "median_home_value",
        "median_gross_rent",
        "median_age",
        "census_year",
        "census_name",
        "housing_source",
        "demographic_source",
    ]
    existing_ordered = [column for column in ordered_columns if column in fused.columns]
    remaining = [column for column in fused.columns if column not in existing_ordered]
    return fused[existing_ordered + remaining]


def ingest_zip_code(
    zip_code: str = DEFAULT_ZIP_CODE,
    start_date: str = DEFAULT_START_DATE,
    config: IngestionConfig | None = None,
) -> pd.DataFrame:
    normalized_zip = normalize_zip_code(zip_code)
    config = config or IngestionConfig.from_environment()
    cache = SQLiteApiCache(config.cache_path)
    http = ResilientHttpClient(config, cache)

    fred = FredClient(http, config)
    census = CensusClient(http, config)
    rapid = RapidRealEstateClient(http, config)

    demographics = census.fetch_demographics(normalized_zip)
    macro_frame = fred.fetch_macro_frame(start_date)
    housing_frame = rapid.fetch_housing_frame(normalized_zip, start_date, demographics)

    return fuse_sources(
        zip_code=normalized_zip,
        macro_frame=macro_frame,
        demographics=demographics,
        housing_frame=housing_frame,
        start_date=start_date,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch, cache, normalize, and fuse real estate valuation source data."
    )
    parser.add_argument("--zip", dest="zip_code", default=DEFAULT_ZIP_CODE, help="5-digit US zip code.")
    parser.add_argument(
        "--start-date",
        default=DEFAULT_START_DATE,
        help="Historical start date in YYYY-MM-DD format.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional CSV output path. Defaults to data/processed/fused_<zip>.csv.",
    )
    parser.add_argument(
        "--no-development-fallback",
        action="store_true",
        help="Disable deterministic fallback housing data when RapidAPI is not configured.",
    )
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    config = IngestionConfig.from_environment()
    if args.no_development_fallback:
        config = IngestionConfig(
            fred_api_key=config.fred_api_key,
            census_api_key=config.census_api_key,
            rapidapi_key=config.rapidapi_key,
            rapidapi_host=config.rapidapi_host,
            rapidapi_real_estate_url=config.rapidapi_real_estate_url,
            cache_path=config.cache_path,
            timeout_seconds=config.timeout_seconds,
            max_retries=config.max_retries,
            allow_development_fallback=False,
        )

    fused = ingest_zip_code(args.zip_code, args.start_date, config)

    output_path = Path(args.output) if args.output else PROCESSED_DIR / f"fused_{args.zip_code}.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fused.to_csv(output_path, index=False)

    logging.info("wrote %s rows x %s columns to %s", len(fused), len(fused.columns), output_path)
    print(fused.tail(5).to_string(index=False))


if __name__ == "__main__":
    main()

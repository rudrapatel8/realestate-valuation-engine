# Phase 1 Data Contract

`data_ingestion.py` produces a monthly Pandas DataFrame and CSV for a requested
zip code. The default output path is:

```text
data/processed/fused_<zip>.csv
```

## Primary Key

- `timestamp`: Month-end timestamp.
- `zip_code`: Five-digit US zip code.

## Housing Columns

- `median_home_price`
- `median_rent`
- `active_listings`
- `days_on_market`
- `housing_observation_count`
- `housing_source`

## Macroeconomic Columns

- `mortgage_30y_rate`
- `fed_funds_rate`
- `unemployment_rate`
- `consumer_price_index`
- `case_shiller_us_home_price_index`

## Demographic Columns

- `population`
- `median_household_income`
- `median_home_value`
- `median_gross_rent`
- `median_age`
- `census_year`
- `census_name`
- `demographic_source`

## Source Flags

Rows populated from live APIs are marked with source values such as
`rapidapi_real_estate` and `us_census_acs5`. Local validation fallback data is
marked with `development_fallback` so later training stages can reject it unless
explicitly allowed.

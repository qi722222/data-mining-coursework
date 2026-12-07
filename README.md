# Beyond Room Type

AIAA 3111 Introduction to Data Mining · Group 3

This project studies the supply of Airbnb listings in Hong Kong. We compare listing weighting, where each listing receives weight 1, with host-account weighting, where each listing receives weight `1 / n` for an account with `n` listings in the snapshot. The main comparison uses the same input features and three clusters. Price and geography are used to interpret the clusters after fitting.

## 1. Environment and data

Run all commands from this folder using Python 3.12. On macOS or Linux:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, create the environment with `py -3.12 -m venv .venv`. The download and run commands below use a shell such as Git Bash, where you can activate it with `source .venv/Scripts/activate`.

Follow [DATA_SOURCES.md](DATA_SOURCES.md) to download the two listing snapshots and district boundaries needed for the main analysis. The same guide lists the extra inputs for the supplementary analyses.

## 2. Source files

```text
.
├── README.md
├── DATA_SOURCES.md
├── requirements.txt
├── scripts/
│   ├── kmeans_baseline.py       # Preprocessing, K-Means and baseline cluster profiles
│   ├── market_checks.py         # Ward, GMM, feature ablations and cross-quarter validation
│   ├── account_sensitivity.py   # Account weighting and held-out-account price checks
│   ├── mixed_type_check.py      # K-prototypes comparison
│   ├── followup_checks.py       # Minimum-stay ablation, fixed-cluster maps, shortlist example
│   ├── weighting_diagnostics.py # Cluster changes by room type and account concentration
│   ├── quote_timing.py          # Same-listing, same-date quote comparisons
│   ├── calendar_availability.py # Two-snapshot availability comparison
│   ├── availability_history.py # Availability across four releases
│   └── gender_pairing.py        # Historical gender-pairing summaries and optional review audit
├── demo/
│   ├── build.py                 # Builds the offline shortlist browser demo
│   ├── sensitivity.py           # Stay-length and budget sensitivity for the shortlist
│   ├── mtr_access.py            # Distance to MTR access points
│   └── index.template.html, styles.css, app.js, shortlist.js
├── docs/
│   └── *.csv                    # Published aggregate tables for historical comparisons
└── data/
    └── hong-kong-igeocom-2026-11-23.zip  # Fixed source archive for the MTR analysis
```

`data/` holds input files. The commands below write new results to `experiments/reproduced/`. Keep the filenames above when copying the source, since several scripts import their peers from the same directory.

## 3. Main analysis

Run the K-Means baseline first. Its labels are inputs to the market, account sensitivity and minimum-stay analyses. The June listings feed the cross-quarter check.

```sh
sept=data/hong-kong-2026-09-20-listings.csv.gz
june=data/hong-kong-2026-06-27-listings.csv.gz
geo=data/hong-kong-2026-09-20-neighbourhoods.geojson
out=experiments/reproduced
baseline="$out/baseline"

python scripts/kmeans_baseline.py --listings "$sept" --output "$baseline"
python scripts/market_checks.py --listings "$sept" --baseline "$baseline" \
  --geojson "$geo" --earlier "$june" --output "$out/market"
python scripts/account_sensitivity.py --listings "$sept" --baseline "$baseline" \
  --output "$out/account_weighting"
python scripts/mixed_type_check.py --listings "$sept" --output "$out/kprototypes"
python scripts/followup_checks.py --listings "$sept" --baseline "$baseline" \
  --geojson "$geo" --output "$out/minimum_stay"
python scripts/weighting_diagnostics.py --listings "$june" "$sept" \
  --output "$out/weighting_diagnostics"
```

| Output directory | Main files |
| --- | --- |
| `baseline/` | `k_sweep.csv`, `labels.csv.gz`, `cluster_profiles_all_k.csv`, `price_coverage_all_k.csv`, per-cluster plots and `run.json` |
| `market/` | `alternative_models.csv`, `feature_ablation.csv`, `cross_quarter.csv`, `host_weighted_profiles.csv`, `prices_within_room_type.csv` and district maps |
| `account_weighting/` | `account_weight_path.csv`, `account_weighted_k_sweep_profiles.csv`, `price_prediction_held_out_hosts.csv` and cluster transition figures |
| `kprototypes/` | `kprototypes_summary.csv` and `kprototypes_profiles.csv` |
| `minimum_stay/` | `stay_ablation_summary.csv`, `fixed_c2_district_weights.csv` and the 45-night `shortlist_example.csv` |
| `weighting_diagnostics/` | `cluster_flows.csv` and room-type and account concentration tables |

## 4. Shortlist demo and supplementary analyses

Run these commands with `out` defined as above. The browser demo uses the September listings and boundaries. Open the generated HTML file directly in a browser. The demo filters the historical snapshot by stay length, budget, occupancy, room type and amenities. It can rank districts by listings or by distinct host accounts.

```sh
python demo/build.py --output "$out/demo/index.html"
python demo/sensitivity.py --output "$out/shortlist_sensitivity"
python demo/mtr_access.py --entrances data/hong-kong-igeocom-2026-11-23.zip \
  --output "$out/mtr_access"
```

Download the additional listings snapshots in [DATA_SOURCES.md](DATA_SOURCES.md) to reproduce the four-release weighting tables archived in [`weighting_history/`](experiments/2026-11-23/weighting_history).

```sh
python scripts/weighting_diagnostics.py --listings \
  data/hong-kong-2025-12-27-listings.csv.gz data/hong-kong-2026-03-29-listings.csv.gz \
  "$june" "$sept" --output "$out/weighting_history"
```

For calendar comparisons and the optional review audit, collect the extra inputs in [DATA_SOURCES.md](DATA_SOURCES.md). The quote-timing command uses June and September for exact-date quote matching and all four releases for the price-coverage audit. The [Airbnb quote pilot log](experiments/2026-11-23/airbnb_quote_pilot/quote_log.csv) is a template for manual data collection. All 36 planned observations are pending, and the quote fields are blank.

```sh
python scripts/quote_timing.py --output "$out/quote_timing" \
  --audit-snapshots 2025-12-27 2026-03-29 2026-06-27 2026-09-20
python scripts/calendar_availability.py --output "$out/calendar_availability"
python scripts/availability_history.py --output "$out/availability_history"
python scripts/gender_pairing.py --output "$out/historical_gender_pairings.csv" \
  --review-audit "$out/review_schema_audit.csv"
python scripts/gender_pairing.py --input docs/airbnb_gender_pairings_5_cities_2019.csv \
  --output "$out/five_city_gender_pairings.csv"
```

The calendar scripts use historical availability and stay rules. The review audit checks the fields available in the Hong Kong records. The gender-pairing analysis uses the separately published historical aggregates listed in the data guide.

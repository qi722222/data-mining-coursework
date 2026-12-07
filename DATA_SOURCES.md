# Data sources and downloads

Run the download commands from the project root. Keep the filenames and leave the `.csv.gz` files compressed. The scripts use fixed Hong Kong releases to reproduce the original experiments. A release date in a filename may differ from the per-listing scrape date.

## 1. Main analysis and shortlist demo

Source: [Inside Airbnb, Get the Data](https://insideairbnb.com/get-the-data/), distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

| Input | Used by |
| --- | --- |
| September 20, 2026 listings (6,614 rows) | Main clustering, weighting and minimum-stay analyses, plus the offline demo |
| June 27, 2026 listings (6,734 rows) | Cross-quarter validation, weighting diagnostics and shortlist sensitivity |
| September 20, 2026 neighbourhood boundaries | District maps and the offline demo |

```sh
mkdir -p data
base=https://data.insideairbnb.com/china/hk/hong-kong

for release in 2026-06-27 2026-09-20; do
  curl -fL --retry 2 "$base/$release/data/listings.csv.gz" \
    -o "data/hong-kong-$release-listings.csv.gz"
done

curl -fL --retry 2 "$base/2026-09-20/visualisations/neighbourhoods.geojson" \
  -o data/hong-kong-2026-09-20-neighbourhoods.geojson
```

## 2. Availability, quote timing and review-schema audit

The June and September calendars support the two-release availability comparison and the quote-timing audit. The December and March listings and calendars extend the availability history and price-coverage audit to four releases. The two review archives are used only by the optional review-schema audit.

```sh
mkdir -p data
base=https://data.insideairbnb.com/china/hk/hong-kong

for release in 2025-12-27 2026-03-29; do
  curl -fL --retry 2 "$base/$release/data/listings.csv.gz" \
    -o "data/hong-kong-$release-listings.csv.gz"
done

for release in 2025-12-27 2026-03-29 2026-06-27 2026-09-20; do
  curl -fL --retry 2 "$base/$release/data/calendar.csv.gz" \
    -o "data/hong-kong-$release-calendar.csv.gz"
done

for release in 2026-06-27 2026-09-20; do
  curl -fL --retry 2 "$base/$release/data/reviews.csv.gz" \
    -o "data/hong-kong-$release-reviews.csv.gz"
done
```

## 3. MTR access points

The project uses the November 23, 2026 iGeoCom GeoJSON release from the [Hong Kong Lands Department](https://data.gov.hk/en-data/dataset/hk-landsd-openmap-development-hkms-digital-geocom). Use the included `data/hong-kong-igeocom-2026-11-23.zip` to reproduce the analysis with the same 611 MTR access points (`TYPE=MTA`). Keep the archive zipped. The [official download endpoint](https://open.hkmapservice.gov.hk/OpenData/directDownload?productName=iGeoCom&sheetName=iGeoCom&productFormat=GEOJSON) serves the latest release.

## 4. Included historical aggregate tables

| File | Source |
| --- | --- |
| `docs/hong_kong_gender_pairings_2019.csv` | Hong Kong rows from Table 5 of [Koh et al. (2019)](https://doi.org/10.1140/epjds/s13688-019-0189-5), CC BY 4.0. |
| `docs/airbnb_gender_pairings_5_cities_2019.csv` | Five-city comparison transcribed from the same table. |
| `docs/airbnb_host_gender_choice_ert_2025.csv` | Rounded shares from Experiment 2 of [Ert et al.](https://doi.org/10.1177/13548166241263877), included as background. |

The first two files contain aggregate counts or shares derived from the published review-linked analysis. The historical tables are separate from the 2026 Hong Kong listing and review snapshots.

## 5. File integrity

The SHA-256 values below identify the input files used for this project. Use `shasum -a 256 <path>` on macOS or `sha256sum <path>` on Linux to check a file.

```text
16789e769de353e0caa597b3bad059a3ed899fb5064d001f0b04634dbcf61d97  data/hong-kong-2025-12-27-calendar.csv.gz
d08b661eb7dc6ff1f6e5c65bd8e1f8511cebfd2f28fdb369d62ab75845bc6a0f  data/hong-kong-2025-12-27-listings.csv.gz
c3d490539e6f3e362b0528888e2b1973a66a685f656ffa32f97fe275965e8497  data/hong-kong-2026-03-29-calendar.csv.gz
62dc5a8aebbd5c94bb4cd34effee466b9fa52d3cf7025e4706d54e627679de81  data/hong-kong-2026-03-29-listings.csv.gz
3e402f25a138b9847c0101b26d9180f79de144062fde9911e67274923492c4dc  data/hong-kong-2026-06-27-calendar.csv.gz
026d98c09fdb5e7b73b42c7413f359621b6fc87c9163a0dd8fcf8cd1dd9588e1  data/hong-kong-2026-06-27-listings.csv.gz
e499bd77627fb1f2b046215f0ad177849ce833827674c6c4fc58e55a2f91461a  data/hong-kong-2026-06-27-reviews.csv.gz
4f259c0f486027ff2a9a94c6943a9ec6797ede5fbaf18a4858887d058fa98d57  data/hong-kong-2026-09-20-calendar.csv.gz
42513d2d330ac57df5682ac8b8c5fb90c098d8c7ad7b78e50bdc029704d1be04  data/hong-kong-2026-09-20-listings.csv.gz
6ed6f92b9463ae32e7173668d6cd57c3e358a5a9b51c07e52ebc30a19956cd1d  data/hong-kong-2026-09-20-neighbourhoods.geojson
649c3d4d9bee0eb05e5ed73ec16db2725cd5409e2eec365b1759bd9fd0d62394  data/hong-kong-2026-09-20-reviews.csv.gz
92f699c8125f2fb45e469d87937841177f34185a1301da6f8742995251e72588  data/hong-kong-igeocom-2026-11-23.zip
```

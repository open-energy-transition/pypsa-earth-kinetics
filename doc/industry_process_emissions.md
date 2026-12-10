<!--
SPDX-FileCopyrightText: PyPSA-Earth Authors
SPDX-License-Identifier: CC-BY-4.0
-->

# Industrial process emissions

## Available methods

The `sector.industry_process_emissions.method` option supports:

- `legacy`: capacity-based estimates using generic emission factors.
  This remains the default for backward compatibility.
- `edgar`: inventory-based estimates using EDGAR fossil CO2 emissions.
- `national`: country-specific inventory data supplied through a CSV file.

## Methodology

Inventory-based methods cover IPCC categories 2.A, 2.B and 2.C.
Emissions are expressed in tCO2/year.

Historical emissions are aligned with the demand base year and
projected using existing industry-specific CAGR assumptions.
This assumes constant emission intensity and uses demand growth
as a proxy for production growth.

EDGAR metal emissions are allocated using legacy emission estimates
as weights. National inventories support direct disaggregation.

## National inventory input

Required columns:

- country_iso3
- reference_year
- ipcc_code
- emissions_tco2
- source

Parent and child categories are reconciled without double counting.

## Explicit ammonia modelling

Inventory-based methods require a reconciliation dataset when
explicit ammonia modelling is enabled.

Required columns:

- country_iso3
- base_year
- method
- carrier
- value
- source

Values represent MWh/year for energy inputs and tCO2/year for
process emissions already included in the chemical industry baseline.

## Japan calibration

Both Japan scenarios use the 2023 national inventory.

| Year | Legacy | EDGAR | National |
| --- | ---: | ---: | ---: |
| 2023 | 88.5631 | 65.2815 | 35.0502 |
| 2030 | 89.6816 | 65.5811 | 35.1218 |

Values are in MtCO2/year.

## Sources

- European Commission, JRC, EDGAR v6.0 GHG emissions, 1970-2018:
  https://edgar.jrc.ec.europa.eu/dataset_ghg60
- Greenhouse Gas Inventory Office of Japan, NIES,
  The GHG Emissions Data of Japan (1990-2023), 2025:
  https://www.nies.go.jp/gio/en/archive/ghgdata/index.html
- NIES, National Greenhouse Gas Inventory Document of Japan, 2025:
  https://www.cger.nies.go.jp/publications/report/i174/en/

The Japan CSV is derived from the GIO data, which is continuously
updated and distributed under the original Terms and Conditions:
https://www.nies.go.jp/gio/en/copyright/index.html

## Limitations

- UNSD and IPCC accounting boundaries may differ.
- Residual overlaps between fuel and process emissions remain possible.
- Categories outside IPCC 2.A-2.C are not included.
- Japanese inventory data refer to fiscal years.
- Ammonia reconciliation has been tested with synthetic data only.
- EDGAR 2026 workbook compatibility remains to be verified.
- Preprocessing tests passed; solved-network validation is pending.

## Reproducing the Japan inventory

Download the original NIES 2025 workbook:

https://www.nies.go.jp/gio/en/archive/ghgdata/ua88o20000099t0j-att/L5-7gas_2025_gioweb_1.0.xlsx

Generate the standardized input:

```bash
python scripts/extract_japan_process_emissions.py \
    /path/to/japan_inventory.xlsx \
    data/demand/national_process_emissions.csv

## Reproducing the Japan inventory

Download the original NIES 2025 workbook:

https://www.nies.go.jp/gio/en/archive/ghgdata/ua88o20000099t0j-att/L5-7gas_2025_gioweb_1.0.xlsx

Generate the standardized input:

    python scripts/extract_japan_process_emissions.py \
        /path/to/japan_inventory.xlsx \
        data/demand/national_process_emissions.csv

The generated CSV is not distributed with the repository.
Metal industry disaggregation follows Table 4-41 of the
2025 National Greenhouse Gas Inventory Document of Japan.

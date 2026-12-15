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

Inventory-based process emissions cover IPCC categories 2.A, 2.B and 2.C.
Reported IPCC 2.D (non-energy product-use) emissions are included separately as direct atmospheric releases, without extrapolation or availability for capture.
Emissions are expressed in tCO2/year.

Historical emissions are aligned with the demand base year and
projected using existing industry-specific CAGR assumptions.
This assumes constant emission intensity and uses demand growth
as a proxy for production growth.

EDGAR metal emissions are allocated using legacy emission estimates
as weights. National inventories support direct disaggregation.
For countries covered by EDGAR, unreported industrial categories and
empty cells contribute zero to the reported total, with warnings for
incomplete coverage. Countries absent from the inventory are rejected.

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

## Historical CO2 reconciliation: Japan 2023

An integration run at 24h resolution with 100 clusters (Status run_025)
completed the workflow, but Gurobi returned a suboptimal solution. The
following values are provisional diagnostics, not the final calibration.

| Sector | Model (MtCO2) | EDGAR 2023 (MtCO2) |
| --- | ---: | ---: |
| Buildings and agricultural energy use | 105.41 | 107.21 |
| Industrial combustion | 145.39 | 163.83 |
| Industrial processes and product use | 37.64 | 53.64 |
| Power and heat generation | 445.30 | 440.78 |
| Transport | 189.36 | 186.41 |
| Comparable total | 923.10 | 951.87 |

The comparison excludes EDGAR non-energy agriculture, fuel exploitation,
and waste-management emissions that do not have equivalent model sectors.
The model includes 35.05 MtCO2 of NIES process emissions (2.A–2.C) and
2.59 MtCO2 of product-use emissions (2.D). These inventory inputs are not
calibrated against EDGAR.

Final energy coverage is 99.99% of classified model consumption. The
comparison includes domestic and international aviation/navigation energy,
while international bunker emissions are excluded from territorial CO2.
Unspecified industries remain included in both Japan scenarios to retain
29.85 TWh of reported 2023 final energy consumption.

### Structural limitations

- The model aggregates 123.25 TWh of industrial coke, coke oven gas,
  blast furnace gas, recovered gases and petroleum coke into coal and oil.
  The secondary-fuel diagnostics preserve the original UNSD commodity
  identities and transformation flows, but do not establish a closed
  physical carbon balance. Coke ovens and blast furnaces are not explicitly
  represented. Avoid inferring missing emissions from supply residuals or
  tuning emission factors to match EDGAR.
- UNSD reports 78.01 TWh of fossil own-use consumption in extraction,
  refining and LNG regasification, including 48.29 TWh of refinery gas.
  The model does not explicitly represent these upstream transformation
  activities. The EDGAR fuel-exploitation sector (46.59 MtCO2) is therefore
  outside the comparable scope. Adding refinery gas as an unrestricted
  primary fuel would not constitute a reconciled carbon balance.
- Electricity dispatch calibration is a separate task: aggregate agreement
  in power-sector CO2 does not establish agreement by generation technology.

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
- Categories outside IPCC 2.A-2.D are not included.
- Japanese inventory data refer to fiscal years.
- Ammonia reconciliation has been tested with synthetic data only.
- The national-inventory pathway does not depend on the EDGAR workbook. The EDGAR pathway uses the 1970–2025 IEA-EDGAR 2026 workbook; validation against EDGAR sector totals remains independent of the model input.
- Preprocessing and solved-network validation completed for Japan 2023 and 2030.

## Reproducing the Japan inventory

The Japan scenarios select the NIES 2025 edition (FY2023 data) through
`sector.industry_process_emissions.national_inventory`:

    data/demand/nies/2025/national_process_emissions.csv

The workflow retrieves the workbook from the
[GIO archive](https://www.nies.go.jp/gio/en/archive/ghgdata/index.html)
and generates the standardized CSV automatically. The dataset metadata
and release are recorded in `configs/datasources_url_map.yaml`.
The original workbook and generated CSV are not distributed with the repository.

To generate the inventory independently, run:

    snakemake -j 1 data/demand/nies/2025/national_process_emissions.csv

Other national inventories can still be supplied through the same
configuration option using a custom CSV path.

Metal industry disaggregation follows Table 4-41 of the
2025 National Greenhouse Gas Inventory Document of Japan.

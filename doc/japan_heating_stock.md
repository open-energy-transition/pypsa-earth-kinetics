<!--
SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors

SPDX-License-Identifier: CC-BY-4.0
-->

# Japan historical heating technology stock (FY2023)

## Motivation

The Japan 2023 model reproduces historical heating fuel consumption,
but its heating capacities are optimised rather than based on the
installed stock. This dataset provides a reference stock for the
historical heating capacity constraints (#72).

## Scope

- Residential and services space and water heating, FY2023.
- Data collection only; the model is not changed.
- Not covered: district heat (#65), biomass supply (#68), spatial
  allocation (#63) and solar thermal (#74).

## Workflow

The dataset is an optional custom dataset (`custom_datasets_retrieval`,
see `data/custom_datasets/README.md`):

```yaml
custom_datasets_retrieval:
  enable: true
  datasets:
    heating_stock: ["JP"]
```

```bash
snakemake -j1 build_custom_datasets
```

1. `retrieve_custom_dataset` downloads the source files listed in
   `data/custom_datasets/heating_stock/JP/sources.csv` into `raw/`.
2. `build_custom_dataset` runs `scripts/custom_datasets/heating_stock_jp.py`
   and writes `heating_stock.csv` and `heat_production.csv` to
   `resources/custom_datasets/heating_stock/JP/`.

Source files and derived data are not version-controlled. Requires
`pdftotext` (poppler).

## Sources

Full register with editions, tables, links, access dates and licences:
`data/custom_datasets/heating_stock/JP/sources.csv`.

| Source | Application |
|---|---|
| HPTCJ Data Book 2024 and 2025, §7, §9–13 | Annual shipments (from JRAIA and METI); residential energy by end use and fuel (from EDMC) |
| MOE household CO2 survey FY2023, e-Stat tables 2-1, 2-3, 2-5, 3-1 | Units in use, by region and city class |
| METI production statistics (e-Stat) | Room air conditioner capacity classes |
| JRAIA | Average service life of room air conditioners; detailed statistics are not public |

Licensing: HPTCJ data are all rights reserved, and reprinting requires
permission. MOE and METI data on e-Stat may be reused with attribution and
a statement of modification. Only the source register and the assumptions
are included in the repository.

## Method

**Stock.** Where the MOE survey reports units in use, these are used
directly (units per household × 55.7 M households). Otherwise, the stock
is reconstructed from annual shipments since FY1990 with a Weibull
survival curve (shape 2, mean lifetime per technology). Shipment years
missing from HPTCJ (FY1991–94, 1996–99, 2001–04) are interpolated
linearly.

**Capacity.** Thermal capacity = units × rated heating output per unit.
Input capacity = thermal capacity / rated efficiency (rated COP for heat
pumps). Low and high values combine the ranges of lifetime, household
count, unit rating and efficiency. All parameters are in
`assumptions.csv`. The stock is reported as installed; no utilisation
factor is applied.

**Carrier mapping.** Kerosene and LPG map to `oil`, and city gas to
`gas`. Gas appliances are split between city gas and LPG by the FY2023
residential energy shares of the two fuels. Reversible air conditioners
are counted once, as space heating heat pumps. Air-to-air units (room and
packaged air conditioners) and air-to-water heat pump water heaters
(EcoCute, commercial units) are kept as separate technologies. Ownership
shares are not used as heat production shares.

**Coverage.** Each row has a `data_basis` (`survey`, `shipments`,
`missing`) and a `coverage_flag`:

| Flag | Meaning |
|---|---|
| `comparable` | Included in the comparison |
| `not comparable: peak rating` | Instantaneous water heaters (gas, kerosene), rated for peak tap flow (about 35 kW) |
| `not comparable: personal heating` | Electric carpets and kotatsu |
| `no model equivalent` | Gas engine heat pumps |
| `includes industry` | HPTCJ §12–13 combine services and industry (packaged air conditioners, commercial heat pump water heaters, gas engine heat pumps); compared with model services |
| `no data` | No source found; capacities empty (unknown), not zero |

**Geography.** National rows are split between the 10 survey regions
and the 3 city classes in proportion to the survey's weighted units per
household; services rows remain national. City class 3 (towns, villages
and cities below 50,000) is a preliminary proxy for the model's rural
heating. Alignment with the model's urban/rural definition, preserving
national totals, belongs to #63.

**Heat production.** Residential final energy by end use and fuel from
HPTCJ §7, multiplied by the number of households. Useful heat applies a
conversion efficiency per fuel. Electricity is not converted, because
its split between heat pumps and resistive heating is unknown.

## Comparison with the model

`scripts/custom_datasets/heating_stock.py` compares the reference with the
PyPSA-Earth-Status table `heat_statistics_by_carrier.csv`, by sector and
technology group:

```bash
cd scripts
python -m custom_datasets.heating_stock \
    --stock ../resources/custom_datasets/heating_stock/JP/heating_stock.csv \
    --status <status tables>/heat_statistics_by_carrier.csv
```

Capacity definitions:

| Quantity | Reference | Model (Status) |
|---|---|---|
| Input capacity | Rated thermal output / rated efficiency | `input_capacity_mw` = link `p_nom_opt` |
| Thermal capacity | Rated thermal output | `heat_capacity_mw` = `p_nom_opt` × efficiency; for heat pumps the snapshot-weighted mean COP |

Air and ground heat pumps are combined, because the model assigns them by
location (urban, rural) and not by heat source.

National capacity, FY2023 (GW, reference central with range). Model:
annual 2023 run, 100 clusters, 24-hour resolution (Status output):

| Group | Model input | Reference input | Model thermal | Reference thermal | Reference / model (thermal) |
|---|---:|---:|---:|---:|---:|
| Heat pump | 2.36 | 167 (92–281) | 7.47 | 693 (506–938) | 93 |
| Oil boiler | 134.93 | 120 (79–176) | 121.44 | 113 (79–148) | 0.93 |
| Gas boiler | 21.30 | 78 (34–131) | 20.67 | 68 (33–106) | 3.3 |
| Resistive heater | 11.17 | 58 (22–72) | 10.05 | 58 (22–72) | 5.7 |
| Biomass boiler | — | 2.5 (1.2–5.3) | — | 1.8 (1.0–2.7) | — |

Model biomass boilers are not part of this run.

Coverage of the two sides:

| Group | Reference covers | Reference excludes or lacks | Model covers |
|---|---|---|---|
| Heat pump | Residential room air conditioners and EcoCute; services and industry packaged air conditioners and heat pump water heaters | Ground-source heat pumps, heat pump floor heating (no data) | Residential and services, space and water heating |
| Oil boiler | Residential kerosene heaters; LPG share of residential gas appliances | Kerosene water heaters (peak rating); services oil boilers (no data) | Residential and services, space and water heating |
| Gas boiler | Residential gas hot-water heating units and gas stoves (city gas share) | Gas water heaters and bath boilers (peak rating, about 1,640 GW); services gas boilers (no data) | Residential and services, space and water heating |
| Resistive heater | Residential electric stoves, storage heaters and water heaters | Electric carpets and kotatsu; services electric boilers (no data) | Residential and services, space and water heating |

Findings:

- **Heat pumps.** The installed heat pump stock is about 93 times the
  model's thermal capacity. Installed capacity, equipment used for
  heating (69% of air conditioners, MOE table 3-1), simultaneously
  available capacity and annual utilisation are different quantities;
  no utilisation factor is applied. Suitable constraints are investigated
  in #72 and #73, in coordination with the upstream heating and cooling
  work in [PyPSA-Earth #1376](https://github.com/pypsa-meets-earth/pypsa-earth/pull/1376)
  (reversible air conditioners, shared heating and cooling capacity).
- **Oil boilers.** National totals agree, but the reference covers the
  residential sector only, while the model total includes services. The
  agreement does not imply agreement by sector.
- **Gas boilers and resistive heaters.** The model is below the reference,
  although the reference covers residential space heating and storage
  water heaters only. Residential gas water heating is mostly supplied by
  instantaneous water heaters, which are excluded. Before capacity
  constraints are imposed (#72), the sectors, technologies and end uses
  of both sides need to be matched.

A generic, optional heating stock validation in PyPSA-Earth-Status is
planned in
[pypsa-earth-status-kinetics #16](https://github.com/open-energy-transition/pypsa-earth-status-kinetics/issues/16).

## Survey cross-check

| Technology | From shipments | MOE survey | Used |
|---|---:|---:|---|
| Room air conditioners | 125 M | 114–127 M | shipments |
| EcoCute | 6.4 M | 8.4–9.4 M | survey |
| Electric water heaters | 2.0 M | 3.8–4.2 M | survey |
| Kerosene stoves and fan heaters | 41 M | 28–31 M | survey |

The age distribution of room air conditioners in the survey matches the
survival curve within 2 percentage points per 5-year band, except for
units from 2000 or earlier (7% in the survey vs. 3% from the curve).

## Gaps and uncertainty

| Gap | Effect |
|---|---|
| Services boilers (gas, oil, electric, biomass) | No source; reported as `no data` |
| Ground-source heat pumps; heat pump floor heating | No source; reported as `no data` |
| Services vs. industry | HPTCJ §12–13 combine both; flagged `includes industry` |
| Missing shipment years | Interpolated; small effect, as most of these units have been retired by FY2023 |
| Unit ratings of electric heaters, commercial water heaters and gas hot-water heating units | Assumed |
| Rated efficiencies | Catalogue values; part-load and seasonal performance ignored |
| City gas vs. LPG | Energy shares applied to unit counts |
| Heat production | Residential only, by fuel rather than by technology |

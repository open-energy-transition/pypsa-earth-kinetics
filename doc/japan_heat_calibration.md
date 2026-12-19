<!--
SPDX-FileCopyrightText: PyPSA-Earth and PyPSA-Eur Authors

SPDX-License-Identifier: CC-BY-4.0
-->

# Japan heat demand calibration

## Motivation

The previous methodology, documented in
[japan_fuel_shares.md](japan_fuel_shares.md), did not explicitly
represent all residential and services heating demand.

The revised methodology reconstructs useful space and water
heating demand from final energy consumption by fuel, while
preserving national final energy balances and avoiding double
counting between direct fuel consumption and heating technologies.

## Sources

| Source | Application |
|---|---|
| [HPTCJ Data Book 2024](https://www.hptcj.or.jp/download/assets/pdf/DataBook_2024.pdf), section 7, PDF page 12 | FY2023 residential heating consumption by fuel and end use |
| HPTCJ Data Book 2024, section 8, PDF page 13 | FY2023 services heating consumption by fuel and end use |
| [METI energy education materials](https://energy-kyoiku.meti.go.jp/wp-content/themes/energy/assets/pdf/teaching-materials/downloads/type-orange/k2/chu_seito_link.pdf) | Household final energy consumption and fuel shares |
| [MOE household CO2 survey, FY2023](https://www.env.go.jp/earth/ondanka/kateico2tokei/energy/detail/05/), figure 2-46, page 69 | Residential space heating technology distribution |
| [MOE household CO2 survey, FY2023](https://www.env.go.jp/earth/ondanka/kateico2tokei/energy/detail/07/), figure 2-117, page 105 | Residential water heating technology distribution |
| [UNSD Energy Statistics](https://data.un.org/) | National final energy consumption by sector and commodity |
| [Japan demand growth rates](japan_growth_rates.md) | Projection of final energy consumption |

The HPTCJ figures are based on the EDMC Energy and Economic
Statistics Handbook, 2025 edition.

## Residential heating shares

HPTCJ reports the following FY2023 consumption values, in
thousand kcal per household per year.

| Fuel | Space heating | Water heating |
|---|---:|---:|
| Electricity | 635 | 231 |
| City gas | 244 | 964 |
| LPG | 73 | 453 |
| Kerosene | 882 | 283 |

Total household final energy consumption is approximately
7,280 thousand kcal per year.

The corresponding fuel shares are 53.0% electricity,
20.1% city gas, 10.5% LPG and 16.0% kerosene.

LPG and kerosene are aggregated under oil, consistently
with the UNSD fuel mapping.

The heating shares are calculated as follows:

    electricity_space = 635 / (7280 * 0.530)
    electricity_water = 231 / (7280 * 0.530)

    gas_space = 244 / (7280 * 0.201)
    gas_water = 964 / (7280 * 0.201)

    oil_space = (73 + 882) / (7280 * (0.105 + 0.160))
    oil_water = (453 + 283) / (7280 * (0.105 + 0.160))

For biomass, the previous heating allocation of 75% is retained
and distributed using the historical fossil-fuel space-to-water
heating ratio of 0.4136:

    biomass_space = 0.75 * 0.4136
    biomass_water = 0.75 * (1 - 0.4136)

The biomass allocation is a modelling assumption rather than
a directly observed end-use distribution.

## Services heating shares

HPTCJ reports FY2023 final energy intensities in thousand
kcal per square metre of floor area.

| Fuel | Space heating | Water heating |
|---|---:|---:|
| Electricity | 4.7 | 2.0 |
| Gas, including LPG | 7.1 | 11.2 |
| Oil | 12.8 | 7.6 |
| Coal | 2.3 | 0.0 |
| Heat | 0.6 | 1.0 |
| Total | 27.5 | 21.8 |

Space heating accounts for 13.7% of total services final
energy consumption in the HPTCJ reference.

The UNSD-based calibration uses the following FY2023 totals:

| Fuel | Final energy (TWh) |
|---|---:|
| Electricity | 302.2405 |
| Gas | 93.5878 |
| Oil | 91.7346 |
| Heat | 0.7668 |
| Total used for scaling | 488.3297 |

LPG consumption, already included in the oil total, amounts
to 11.4120 TWh.

The scaling factor and gas allocation are:

    scale = 488.3297 * 0.137 / 27.5
    gas_fraction = 93.5878 / (93.5878 + 11.4120)

HPTCJ gas intensities include both city gas and LPG.
They are therefore redistributed between the model gas
and oil categories:

    electricity_space = 4.7 * scale / 302.2405
    electricity_water = 2.0 * scale / 302.2405

    gas_space = 7.1 * gas_fraction * scale / 93.5878
    gas_water = 11.2 * gas_fraction * scale / 93.5878

    oil_space = (
        12.8 + 7.1 * (1 - gas_fraction)
    ) * scale / 91.7346

    oil_water = (
        7.6 + 11.2 * (1 - gas_fraction)
    ) * scale / 91.7346

Coal is excluded from this heating reconstruction.
Services biomass heating shares are set to zero as
a modelling assumption.

## Conversion to useful heat

The effective electrical heating efficiency accounts for
the combination of heat pumps and resistive heating.

The MOE FY2023 survey reports the following equipment shares
for space heating:

| Technology | Share (%) |
|---|---:|
| Electric air conditioning | 39.4 |
| Electric stoves | 7.2 |
| Electric carpets and kotatsu | 16.4 |
| Electric storage heaters | 0.7 |
| Electric floor heating | 0.8 |

For water heating:

| Technology | Share (%) |
|---|---:|
| Heat pump water heaters | 16.8 |
| Conventional electric water heaters | 7.6 |

The heat pump fractions among electric heating technologies
are calculated as:

    hp_space = 39.4 / (39.4 + 7.2 + 16.4 + 0.7 + 0.8)
    hp_water = 16.8 / (16.8 + 7.6)

The calibration adopts the following representative
conversion efficiencies and coefficients of performance:

| Technology | Efficiency or COP |
|---|---:|
| Space heating heat pump | 2.341 |
| Water heating heat pump | 2.921 |
| Resistive heating | 0.90 |
| Gas boiler | 0.97 |
| Oil boiler | 0.90 |
| Biomass boiler | 0.82 |

These are calibration assumptions. Their independent
technology-specific source attribution remains to be completed.

The effective electrical heating efficiency is calculated
using a weighted harmonic mean:

    efficiency = 1 / (
        hp_fraction / heat_pump_cop
        + (1 - hp_fraction) / resistive_efficiency
    )

This gives:

    electricity_space_efficiency = 1.442330164478328
    electricity_water_efficiency = 1.7188062037106508

The same effective efficiencies are applied to residential
and services heating due to the lack of a separate services
technology distribution.

The calculation treats equipment shares as proxies for
useful heat production shares. This is an approximation,
not a directly observed production mix.

## Calibration parameters

The resulting parameters are stored in
`data/demand/heat_end_use_shares.csv`.

| Sector | Fuel | Space share | Water share | Space efficiency | Water efficiency |
|---|---|---:|---:|---:|---:|
| Residential | Electricity | 0.164576 | 0.059869 | 1.442330 | 1.718806 |
| Residential | Gas | 0.166749 | 0.658794 | 0.97 | 0.97 |
| Residential | Oil | 0.495024 | 0.381505 | 0.90 | 0.90 |
| Residential | Biomass | 0.310200 | 0.439800 | 0.82 | 0.82 |
| Services | Electricity | 0.037831 | 0.016098 | 1.442330 | 1.718806 |
| Services | Gas | 0.164502 | 0.259496 | 0.97 | 0.97 |
| Services | Oil | 0.359916 | 0.233831 | 0.90 | 0.90 |
| Services | Biomass | 0.000000 | 0.000000 | 0.82 | 0.82 |

The CSV retains the full numerical precision.

## Model implementation

### Final energy allocation

For each sector and fuel, projected final energy consumption
is divided into space heating, water heating and other uses:

    final_space = final_total * space_share
    final_water = final_total * water_share
    final_other = final_total - final_space - final_water

Useful heat demand is calculated as:

    useful_space = final_space * space_efficiency
    useful_water = final_water * water_efficiency

Direct electricity and fuel loads retain only the non-heating
portion of final energy consumption when heat is enabled.

### Purchased and direct renewable heat

UNSD heat consumption is separated into purchased heat,
direct geothermal heat and direct solar thermal heat using
the commodity-level statistics.

Purchased heat is allocated to central heating buses when
`district_heating.use_purchased_heat` is enabled.

Direct geothermal heat is represented by fixed generators
with prescribed dispatch profiles.

Direct solar thermal heat is included in reconstructed
useful heat demand and represented by solar thermal generators.

### Historical fuel mix

When `enforce_historical_heat_fuel_mix` is enabled, annual
final energy consumption for heating is constrained separately
for each calibrated country, sector and fuel.

The constraints apply to:

- Electricity input to heat pumps and resistive heaters.
- Gas input to gas boilers.
- Oil input to oil boilers.
- Biomass input to biomass boilers.
- Direct solar thermal generation.

Annual energy is calculated using snapshot weightings.
The historical constraints require a full 8,760-hour year.

Future scenarios can disable these constraints, allowing
the optimization to determine the heating technology mix.

### Temporal resolution

Heat demand, solar thermal availability and heat pump COP
profiles are aligned to the network snapshots using mean
aggregation over regularly spaced intervals.

### Relevant scripts

- `scripts/build_base_energy_totals.py`
- `scripts/prepare_energy_totals.py`
- `scripts/prepare_heat_data.py`
- `scripts/prepare_sector_network.py`
- `scripts/solve_network.py`

## Limitations

- FY2023 end-use shares are retained for future demand projections.
- Fiscal-year reference data are applied to calendar-year simulations.
- Equipment prevalence is used as a proxy for useful heat production shares.
- Representative COPs and boiler efficiencies require independent source attribution.
- Residential electrical heating efficiencies are also applied to services.
- Biomass heating allocations are assumptions rather than observed end-use shares.
- Services coal heating is excluded from the reconstruction.
- Purchased heat and direct renewable heat use national commodity shares.
- Direct geothermal generation profiles and capacities are reconstructed,
  rather than derived from observed plant-level data.
- Historical fuel constraints calibrate annual consumption, not installed
  heating capacities or individual technology production shares.
- Independent validation of useful heat demand, technology production,
  installed thermal capacity and heat pump performance remains necessary.

## Validation status

Both the 2023 and 2030 annual overnight scenarios were successfully
optimized with 100 spatial clusters and three-hour temporal resolution
(2,920 snapshots representing 8,760 hours).

In 2023, historical heating fuel constraints were satisfied within
0.28 MWh. Residential oil consumption differed from the revised UNSD
reference by approximately 0.06%.

Historical heating technology stocks and prospective deployment remain
follow-up activities. Myopic optimization has not been validated.

See [PR #58](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/58)
for the detailed results.

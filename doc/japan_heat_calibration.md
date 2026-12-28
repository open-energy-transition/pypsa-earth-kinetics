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
| [Japan heating and cooling reference data](japan_heating_reference_data.md) | Heat pump COPs and heater efficiencies |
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
| Electricity | 288.2835 |
| Gas | 98.5998 |
| Oil | 89.7059 |
| Heat | 0.7668 |
| Total used for scaling | 477.3560 |

Oil comprises gas oil and diesel, kerosene, LPG, kerosene-type jet fuel
and fuel oil. Heat comprises purchased heat and direct geothermal and
solar thermal heat. Fuelwood and industrial waste are reported
separately as biomass and waste.

LPG consumption, already included in the oil total, amounts
to 10.3773 TWh (790.35 kt at 0.01313 TWh/kt).

The scaling factor and gas allocation are:

    scale = 477.3560 * 0.137 / 27.5
    gas_fraction = 98.5998 / (98.5998 + 10.3773)

HPTCJ gas intensities include both city gas and LPG.
They are therefore redistributed between the model gas
and oil categories:

    electricity_space = 4.7 * scale / 288.2835
    electricity_water = 2.0 * scale / 288.2835

    gas_space = 7.1 * gas_fraction * scale / 98.5998
    gas_water = 11.2 * gas_fraction * scale / 98.5998

    oil_space = (
        12.8 + 7.1 * (1 - gas_fraction)
    ) * scale / 89.7059

    oil_water = (
        7.6 + 11.2 * (1 - gas_fraction)
    ) * scale / 89.7059

Services coal (about 1.4 TWh of coke oven coke) is added to
services electricity when `sector.coal.shift_to_elec` is enabled,
as in the Japan scenarios, and therefore receives the electricity
end-use shares.

Services biomass heating shares are set to zero as a provisional
modelling assumption. UNSD reports 13.8 TWh of fuelwood in services.
The MAFF woody biomass survey covers facilities that operate woody
biomass boilers and records about 0.6 TWh of wood used by commercial
and public facilities, almost all for hot water and space heating.
The two statistics differ in coverage: UNSD includes all fuelwood
attributed to the sector, including uses and users outside the MAFF
survey, while MAFF excludes facilities without boilers and households.
The difference therefore does not show that services biomass heating
is zero.

Allocating the MAFF quantity to heating while preserving the UNSD
total (shares of 0.6 / 13.8, split by the residential space-to-water
ratio) increases 2023 useful heat by about 0.5 TWh and reduces the
non-heating services biomass load by 0.6 TWh. Applying the residential
allocation of 75% to the whole UNSD quantity gives an upper bound of
about 8.5 TWh of additional useful heat.

## Conversion to useful heat

The effective electrical heating efficiency accounts for
the combination of heat pumps and resistive heating.

The MOE FY2023 survey reports the share of households by most-used
heating device. For electric space heating:

| Technology | Share (%) |
|---|---:|
| Electric air conditioning | 39.4 |
| Electric stoves | 7.2 |
| Electric carpets and kotatsu | 16.4 |
| Electric storage heaters | 0.7 |
| Electric floor heating | 0.8 |

For electric water heating:

| Technology | Share (%) |
|---|---:|
| Heat pump water heaters | 16.8 |
| Conventional electric water heaters | 7.6 |

The heat pump fractions among electric heating technologies
are calculated as:

    hp_space = 39.4 / (39.4 + 7.2 + 16.4 + 0.7 + 0.8)
    hp_water = 16.8 / (16.8 + 7.6)

Each household is counted once, by its main device. The fractions
are used as shares of heat delivered, and the effective electrical
heating efficiency is calculated as a weighted harmonic mean:

    efficiency = 1 / (
        hp_fraction / heat_pump_cop
        + (1 - hp_fraction) / resistive_efficiency
    )

This treats every household as delivering the same annual useful heat,
whatever its main device. Equipment ratings, utilisation and the
heating service provided differ between devices (a kotatsu heats a
person, an air conditioner a room), so this is a major source of
uncertainty. Allocating electricity by the ANRE winter split instead
changes 2023 useful heat by more than the revision of the efficiencies
(see [Useful heat demand](#useful-heat-demand)). The approximation is
kept because no annual energy-based split of heating electricity by
device is available.

The calibration adopts the following seasonal conversion
efficiencies and coefficients of performance. Sources are listed in
[japan_heating_reference_data.md](japan_heating_reference_data.md).

| Technology | Space heating | Water heating | Basis |
|---|---:|---:|---|
| Heat pump (COP) | 2.8 | 2.5 | Annual room air conditioner COP 2.8–3.6; EcoCute rated 3.25, measured system COP about 2.0 |
| Resistive heating | 1.0 | 0.76 | Direct room heaters; storage water heaters with standing losses |
| Gas, residential and services | 0.85 | 0.78 | Gross calorific value, consistent with UNSD natural gas in terajoules |
| Oil, residential | 0.95 | 0.86 | Net calorific value; open-flue kerosene heaters, FF heaters and water heaters |
| Oil, services | 0.86 | 0.86 | Net calorific value; boilers and water heaters |
| Biomass | 0.82 | 0.82 | Representative boiler efficiency |

Gas space heating combines FF heaters (0.82) and open-flue fan heaters.
Water heating uses the energy-code default seasonal efficiencies for
heaters of unspecified type: 0.782 for gas, including LPG, and 0.813 for
kerosene, both on a gross basis. For oil, these are converted to a net
basis with net-to-gross ratios of 0.914 (LPG) and 0.937 (kerosene),
consistently with the net conversion factors applied to UNSD oil
products, and weighted by HPTCJ water heating consumption
(LPG 453, kerosene 283 thousand kcal per household):

    oil_water_efficiency = (
        453 * 0.782 / 0.914 + 283 * 0.813 / 0.937
    ) / (453 + 283)

This gives:

    electricity_space_efficiency = 1.646608
    electricity_water_efficiency = 1.459330

The same effective electrical efficiencies are applied to residential
and services heating due to the lack of a separate services
technology distribution.

### Calorific basis

| Quantity | Basis | Reference |
|---|---|---|
| UNSD natural gas, in terajoules | Gross calorific value | [UNSD Energy Statistics Yearbook 2023, units and conversion factors](https://unstats.un.org/unsd/energystats/pubs/yearbook/2023/07umc.pdf): UNSD applies 0.9 to obtain a net basis |
| UNSD oil products, in kilotonnes | Net, converted with UNSD default net calorific values | `get_conv_factors` in `scripts/_helpers.py` |
| Gas CO2 intensity, 0.198 tCO2/MWh | Net (50 GJ/t methane) | Technology cost data |
| Decentral gas and biomass boiler efficiencies, 0.97 and 0.82 | Net, annual average | Technology cost data (Danish Energy Agency) |
| Gas fuel price | Gross (price per MMBtu) | Technology cost data |

The useful heat reconstruction is consistent with the UNSD quantities:
gas efficiencies are on a gross basis and oil efficiencies on a net
basis. Elsewhere, UNSD gas consumption in terajoules is converted
directly to MWh and combined with the net CO2 intensity. Emissions from
gas consumed by final demand are therefore overstated by about 11%
(about 6.8 MtCO2 for the 342 TWh of FY2023 final natural gas
consumption), and new-build gas boilers in future scenarios (0.97 net,
about 0.87 gross) are more efficient than their gross fuel input
implies. This applies to all countries using UNSD statistics and is not
corrected in the Japan calibration.

## Calibration parameters

The resulting parameters are stored in
`data/demand/heat_end_use_shares.csv`.

| Sector | Fuel | Space share | Water share | Space efficiency | Water efficiency |
|---|---|---:|---:|---:|---:|
| Residential | Electricity | 0.164576 | 0.059869 | 1.646608 | 1.459330 |
| Residential | Gas | 0.166749 | 0.658794 | 0.85 | 0.78 |
| Residential | Oil | 0.495024 | 0.381505 | 0.95 | 0.860226 |
| Residential | Biomass | 0.310200 | 0.439800 | 0.82 | 0.82 |
| Services | Electricity | 0.038771 | 0.016498 | 1.646608 | 1.459330 |
| Services | Gas | 0.154936 | 0.244407 | 0.85 | 0.78 |
| Services | Oil | 0.357251 | 0.229749 | 0.86 | 0.86 |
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

Decentral gas, oil and biomass boilers in calibrated countries then use
the sector-specific efficiencies implied by the end-use shares
(useful heat divided by final heating energy), so that the constrained
fuel inputs supply the reconstructed useful heat. Their capacity costs,
which are input-based, are rescaled with the efficiency, so the cost
per unit of thermal capacity is unchanged.

Annual energy is calculated using snapshot weightings.
The historical constraints require a full 8,760-hour year.

Future scenarios can disable these constraints, allowing
the optimization to determine the heating technology mix.

### Rated and seasonal efficiencies

The efficiencies above are seasonal: they convert annual fuel input
into annual useful heat. The historical heating stock in
[japan_heating_stock.md](japan_heating_stock.md) is based on rated
efficiencies. The two are not interchangeable.

Links are sized by input. With a seasonal efficiency, a link of input
capacity `p_nom` supplies at most `p_nom * seasonal_efficiency` of
heat. A rated thermal capacity is therefore converted into link input
capacity as:

    p_nom = rated_thermal_capacity / seasonal_efficiency

This keeps the rated thermal capacity. The result differs from the
rated input capacity (`rated_thermal_capacity / rated_efficiency`) by
`rated_efficiency / seasonal_efficiency`, for example about 1.2 for
gas boilers rated at 0.95 with a seasonal efficiency of 0.79. For heat
pumps, the thermal capacity varies with the COP profile, so a rated
thermal capacity is converted with the rated COP
(`p_nom = rated_thermal_capacity / rated_cop`), and the seasonal COP
only affects annual energy.

In future scenarios, surviving historical equipment should keep its
historical seasonal efficiency, while new equipment uses the
technology cost data. Without historical fuel constraints, all boilers
currently use the technology cost data, while useful heat demand is
reconstructed with FY2023 seasonal efficiencies.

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

- FY2023 end-use shares and efficiencies are retained for future demand
  projections; changes in the heating equipment stock are not reflected
  in the 2030 useful heat demand.
- Fiscal-year reference data are applied to calendar-year simulations.
- Most-used device shares approximate, but do not measure, heat delivered
  by heat pumps and resistive heaters. This is the largest single source
  of uncertainty.
- Residential electrical heating efficiencies are also applied to services.
- Biomass heating allocations, including the zero services share, are
  assumptions rather than observed end-use shares.
- UNSD natural gas is on a gross basis, while gas CO2 intensities and
  technology efficiencies are on a net basis.
- The seasonal heat pump COPs of the reconstruction differ from the
  time-varying COP profiles used in dispatch.
- Services coal is represented as electricity.
- Services purchased heat is zero in UNSD, although heat supply companies
  sold about 2.6 TWh of heat in FY2023.
- Purchased heat and direct renewable heat use national commodity shares.
- Direct geothermal generation profiles and capacities are reconstructed,
  rather than derived from observed plant-level data.
- Historical fuel constraints calibrate annual consumption, not installed
  heating capacities or individual technology production shares.

## Useful heat demand

Reconstructed useful heat demand for Japan, in TWh:

| Year | Residential | Services | Total |
|---|---:|---:|---:|
| 2023 | 250.1 | 103.2 | 353.2 |
| 2030 | 232.8 | 91.9 | 324.7 |

Final energy is preserved by sector and fuel. Varying each efficiency
across its sourced range (space heating COP 2.3–3.6, water heating COP
2.0–3.25, gas water heating 0.70–0.84, other efficiencies by up to
±0.06) gives a 2023 range of 329–378 TWh. The space heating COP and the
gas water heating efficiency have the largest individual effects
(about ±7 TWh each).

The most-used device shares imply that heat pumps consume about 36% of
electric space heating input. ANRE winter guidance attributes 52–69% of
household heating electricity to air conditioners, based on an earlier
survey of a single winter day. Using that split with an arithmetic mean
would increase 2023 useful heat by 15–31 TWh.

Efficiency assumptions change useful heat but not the non-heating
direct loads. Compared with the previous parameters, the revised
services end-use shares increase 2023 non-heating services gas and oil
demand by 2.4 and 0.6 TWh and reduce non-heating services electricity
by 0.4 TWh. Residential direct loads are unchanged.

The useful heat values reconstructed with the previous efficiency
assumptions (0.97 for gas, 0.90 for oil and resistive heating, COPs of
2.341 and 2.921) were 372.9 TWh in 2023 and 342.8 TWh in 2030.

## Model results

Annual simulations with 100 clusters and 3-hour resolution compare the
previous and revised parameters, with otherwise identical inputs and
solver settings. The 2023 runs enforce the historical heating fuel mix.
Capacities follow the conventions in
[japan_heating_stock.md](japan_heating_stock.md): input capacity is the
link capacity, thermal capacity the link capacity multiplied by the
efficiency (the snapshot-weighted mean COP for heat pumps).

| Quantity | 2023 previous | 2023 revised | 2030 previous | 2030 revised |
|---|---:|---:|---:|---:|
| Useful heat, residential space (TWh) | 125.9 | 134.9 | 116.8 | 125.3 |
| Useful heat, residential water (TWh) | 131.8 | 112.9 | 123.5 | 105.4 |
| Useful heat, services space (TWh) | 60.5 | 59.0 | 53.8 | 52.8 |
| Useful heat, services water (TWh) | 51.7 | 43.5 | 45.7 | 38.4 |
| Heat loads, total (TWh) | 372.9 | 353.2 | 342.7 | 324.7 |
| Max. deviation from historical fuel targets (TWh) | 0.000 | 0.000 | – | – |
| Heat from heat pumps (TWh) | 64.6 | 74.4 | 117.6 | 96.5 |
| Heat from resistive heaters (TWh) | 46.4 | 43.8 | 1.7 | 1.8 |
| Heat from gas boilers (TWh) | 126.3 | 102.0 | 44.3 | 41.8 |
| Heat from oil boilers (TWh) | 134.7 | 133.2 | 149.5 | 154.9 |
| Heat from biomass boilers (TWh) | 0.03 | 0.03 | 28.6 | 28.7 |
| Direct solar thermal / geothermal heat (TWh) | 1.5 / 1.3 | 1.5 / 1.3 | 0.01 / 1.2 | 0.01 / 1.2 |
| Purchased heat (TWh) | 0.04 | 0.04 | 0.04 | 0.04 |
| Thermal capacity, heat pumps (GW) | 7.4 | 8.6 | 13.8 | 11.3 |
| Thermal capacity, resistive heaters (GW) | 18.4 | 17.7 | 13.4 | 13.7 |
| Thermal capacity, gas boilers (GW) | 21.4 | 20.2 | 9.3 | 8.9 |
| Thermal capacity, oil boilers (GW) | 141.7 | 145.7 | 132.5 | 137.5 |
| Input capacity, heat pumps / resistive / gas / oil (GW) | 2.3 / 20.4 / 22.1 / 157.5 | 2.7 / 19.7 / 25.3 / 163.1 | 4.4 / 14.8 / 9.5 / 147.2 | 3.6 / 15.2 / 9.1 / 152.8 |
| Heat pump seasonal COP | 3.18 | 3.15 | 3.15 | 3.15 |
| Full-load hours, heat pumps / gas / oil (h) | 8,708 / 5,894 / 951 | 8,695 / 5,041 / 914 | 8,535 / 4,735 / 1,129 | 8,532 / 4,669 / 1,126 |
| CO2 emissions, total / boilers (Mt) | 921.3 / 64.3 | 921.4 / 63.6 | 746.9 / 51.7 | 746.9 / 52.7 |
| System cost (trillion JPY) | 21.92 | 21.96 | 20.21 | 20.13 |
| Load shedding (TWh) | 0 | 0 | 0 | 0 |

In 2023, all historical heating fuel targets are met and no load is shed.
Electricity input to heat pumps and resistive heaters is fixed at
72.2 TWh. The model assigns 33% of it to heat pumps, whose time-varying
COP profiles give a seasonal COP of 3.15, above the reconstruction values
of 2.8 and 2.5. The resulting surplus of about 3 TWh of heat is
dissipated as standing losses of water tanks (2.9 TWh, compared with
1.9 TWh with the previous parameters). Heat pump COPs used in the
reconstruction and in dispatch should therefore be aligned.

In 2030, the revised reconstruction reduces heat demand by 18 TWh and
system cost by 0.4%. Total emissions are unchanged because the CO2 limit
is binding. Heat pumps operate as base load (about 8,500 full-load
hours), so the lower water heating demand reduces their output by
21 TWh, while oil boiler output increases by 5 TWh. Compared with the
2023 historical mix, gas boilers and resistive heaters are largely
replaced by heat pumps, oil and biomass boilers in both cases. The revised
reconstruction does not change this pattern, which results from the
unrestricted replacement of existing heating equipment.

Thermal capacities in 2023 compared with the historical stock reference
(central values, GW):

| Group | Model, revised | Stock reference | Reference / model |
|---|---:|---:|---:|
| Heat pumps | 8.6 | 693 | 81 |
| Oil boilers | 145.7 | 113 | 0.78 |
| Gas boilers | 20.2 | 68 | 3.4 |
| Resistive heaters | 17.7 | 58 | 3.3 |
| Biomass boilers | 0.005 | 1.8 | – |

The coverage and rating differences listed in
[japan_heating_stock.md](japan_heating_stock.md) apply: the reference
counts installed rated capacity, while the model builds only the
capacity needed to supply the constrained annual fuel use. Compared with
24-hour resolution, the 3-hour runs require more oil boiler and
resistive heater capacity to cover demand peaks.

<!--
SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors

SPDX-License-Identifier: CC-BY-4.0
-->

# Historical heating capacities

By default, decentral heating technologies are extendable and their
capacities are optimised, also in historical years. With
`historical_heating_capacities`, the capacities of residential and services
decentral heating follow an installed equipment stock instead. In the stock
year, they are fixed or bounded. In later years, the surviving stock is
added as existing capacity.

The option is off by default and does not change the model unless enabled.

## Configuration

```yaml
sector:
  historical_heating_capacities:
    enable: true
    countries: ["JP"]
    mode: fixed               # fixed | bounds | min
    estimate: central         # central | low | high
    accepted_coverage: [comparable]
    regional: true
    heat_pump_output_limit: true
```

Each country needs a `heating_stock` custom dataset (see
`data/custom_datasets/README.md`). It is built automatically when
needed. The heat sector must be enabled.

## Input

`resources/custom_datasets/heating_stock/{country}/`:

| File | Content | Required |
|---|---|---|
| `heating_stock.csv` | Stock by technology in the schema `STOCK_COLUMNS` of `scripts/custom_datasets/heating_stock.py`: sector, end use, model technology, operating mode, data basis, coverage flag, and input and thermal capacity (central, low, high), national and optionally regional | yes |
| `survival.csv` | Share of the stock still in use by technology and year (`SURVIVAL_COLUMNS`) | for years after the stock year |

`data/custom_datasets/heating_stock/{country}/areas.csv` (optional) maps
GADM areas (`gadm_id`) to the regions of the stock (`geography`). It is
needed to use the regional rows.

Schema conventions:

| Column | Values |
|---|---|
| `sector` | `residential`, `services`, `services_industry` (counted as services) |
| `model_technology` | `air heat pump`, `ground heat pump`, `gas boiler`, `oil boiler`, `biomass boiler`, `resistive heater`, `solar thermal`; empty if there is no model equivalent |
| `operating_mode` | `heating`, `reversible` (heats or cools with one unit, counted as heating), `cooling` (left out) |
| `data_basis` | `survey`, `shipments`, `missing` (no data: capacity unknown, not zero) |
| `coverage_flag` | `comparable`, or one or more limitations separated by `; ` |

## Method

**Bounds.** The stock rows of each sector and technology are classified:

| Row | Lower bound | Upper bound |
|---|---|---|
| Coverage flags all in `accepted_coverage` | counted | counted |
| Other rows with data, e.g. `not comparable: peak rating`, `includes industry` | — | counted |
| `data_basis` `missing` | — | unknown (no upper bound) |
| No model technology, `no model equivalent`, `cooling` | left out | left out |

A stock is complete when all its rows are accepted. Then the lower and
upper bounds are equal.

**Modes in the stock year.**

| Mode | Complete stock | Other stock |
|---|---|---|
| `fixed` | fixed capacity | lower and upper bound (`estimate`) |
| `bounds` | lower bound (low estimate), upper bound (high estimate) | same |
| `min` | lower bound (`estimate`) | same |

A technology without data for a sector keeps the default behaviour
(extendable, unbounded).

**Later years.** The stock is multiplied by the surviving share in the
planning year. Units installed after the stock year are not counted. The
lower bound (`estimate`) is added as non-extendable assets named
`"{asset} existing"`, with build year equal to the stock year. The original
assets stay extendable for new capacity. The surviving stock is not
carried forward from a solved network.

**Spatial allocation.** National rows are distributed to the nodes of the
country in proportion to the annual heat demand of the row's sector and end
use (space, water). Where regional rows and `areas.csv` exist, each region's
capacity is distributed to the nodes that overlap it. Each node is weighted
by its heat demand times its share of the region's population. Population
comes from the GADM areas, split by overlapping area. A region without a
node is distributed nationally. The total of each row is preserved.

Space and water heating share one heat bus per sector and node. Each node's
capacity is split between its rural and urban decentral heat buses in
proportion to their annual heat load. Space heating equipment on a shared
bus can supply water heating, and the other way round.

**Heat pumps.** The model assigns heat pumps by location: air-source on
urban buses, ground-source on rural buses. Stock heat pumps are assigned to
the heat pump of each bus, whatever their heat source.

## Capacity conventions

The stock gives rated thermal output. Capacities are converted to the
model convention:

| Asset | Model capacity |
|---|---|
| Boilers, resistive heaters (links) | rated thermal output / link efficiency |
| Heat pumps (links, time-varying COP) | rated input = rated thermal output / rated COP of the stock |
| Solar thermal (generators) | rated thermal output |

Boiler and resistive heater capacities use the efficiency in the network
after all heating efficiency adjustments. The modelled maximum heat output
therefore equals the rated output.

For heat pumps, the input capacity is constant and the output varies with
the COP. With `heat_pump_output_limit`, output is limited to the rated
output: `p_max_pu = min(1, rated COP / COP(t))`.

## Diagnostics

`solve_network`:

- Before solving, a historical heating fuel target that exceeds the
  maximum use of its assets raises an error. This is checked only for
  assets whose capacities are all bounded. The conflict is reported, not
  relaxed.
- After solving, load shedding on heat buses is logged. With historical
  heating constraints it is logged as an error: the result does not
  reproduce historical heating.
- After solving, heat lost in decentral water tanks is logged by sector. A
  loss above 1% of the heat load is a warning. Charging and discharging in
  the same snapshot dissipates heat. With annual fuel targets, a large
  loss shows that the fuel use implies more useful heat than the demand.
  An example is electricity used in heat pumps rather than resistive
  heaters: the electricity target is met, and the surplus heat is
  discarded.

## Limitations

- The capacities are installed capacities. Equipment that is not used,
  and the share of reversible units used for heating, are not
  represented.
- Simultaneous operation of reversible heat pumps for heating and cooling
  is not constrained.
- Retirement follows the survival curve; early retirement is not
  represented.
- With myopic foresight, only the stock year is supported: later horizons
  inherit capacity from the previous horizon.
- District heating is not covered.

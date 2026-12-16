<!--
SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors

SPDX-License-Identifier: CC-BY-4.0
-->

# Heating stock, Japan (FY2023)

Methodology: `doc/japan_heating_stock.md`.

| File | Content |
|---|---|
| `sources.csv` | Source register: edition, table, link, access date, licence; files retrieved are referenced by data inventory entry and version |
| `assumptions.csv` | Lifetimes, unit ratings, efficiencies and other parameters |

Built by `scripts/custom_datasets/heating_stock_jp.py` into
`resources/custom_datasets/heating_stock/JP/`:

| File | Content |
|---|---|
| `heating_stock.csv` | Units, input and thermal capacity (central, low, high) by technology; national, 10 regions and 3 city classes |
| `heat_production.csv` | Residential final energy and useful heat by end use and fuel |
| `extracts/` | Source tables as parsed |

Source files: entries `hptcj_databook` and `moe_household_co2_table_*` in
`configs/datasources_url_map.yaml`. Requires `pdftotext` (poppler).

# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Country-agnostic parts of the historical heating stock dataset.

Country modules (``heating_stock_<country>.py``) build a table with the
columns in ``STOCK_COLUMNS`` and, optionally, the share of the stock still in
use in later years (``SURVIVAL_COLUMNS``). This module provides the shared
survival curve and the comparison with the heat statistics of
PyPSA-Earth-Status.

Capacity definitions
--------------------
- Reference input capacity: rated thermal output / rated efficiency (COP for
  heat pumps).
- Reference thermal capacity: rated thermal output of the equipment.
- Model input capacity: ``p_nom_opt`` of the heating links (``bus0`` side),
  Status ``input_capacity_mw``.
- Model thermal capacity: ``p_nom_opt`` x efficiency, Status
  ``heat_capacity_mw``. For heat pumps the efficiency is the
  snapshot-weighted mean COP, not a rated COP.

Usage
-----
    python scripts/custom_datasets/heating_stock.py \\
        --stock resources/custom_datasets/heating_stock/JP/heating_stock.csv \\
        --status <status tables>/heat_statistics_by_carrier.csv
"""

import argparse
import re
from math import gamma

import numpy as np
import pandas as pd

STOCK_COLUMNS = [
    "reference_year",
    "geography",
    "geography_level",
    "sector",
    "end_use",
    "technology",
    "model_technology",
    "model_carrier",
    "operating_mode",
    "data_basis",
    "equipment_count",
    "equipment_count_low",
    "equipment_count_high",
    "input_capacity_mw",
    "input_capacity_low_mw",
    "input_capacity_high_mw",
    "thermal_capacity_mw",
    "thermal_capacity_low_mw",
    "thermal_capacity_high_mw",
    "source_id",
    "estimation_method",
    "coverage_flag",
    "notes",
]

# operating_mode values
HEATING = "heating"  # heating only (space or water)
COOLING = "cooling"  # cooling only
REVERSIBLE = "reversible"  # one unit heats or cools, e.g. air conditioners

SURVIVAL_COLUMNS = [
    "technology",
    "year",
    "surviving_share",
    "surviving_share_low",
    "surviving_share_high",
    "basis",
]

# data_basis values
SURVEY = "survey"  # units in use reported by a survey
SHIPMENTS = "shipments"  # stock reconstructed from annual shipments
MISSING = "missing"  # no source found; capacity unknown, not zero

# coverage_flag values; a row may carry several, separated by "; "
COMPARABLE = "comparable"
NO_DATA = "no data"
PEAK_RATING = "not comparable: peak rating"
PERSONAL_HEATING = "not comparable: personal heating"
NO_MODEL_EQUIVALENT = "no model equivalent"
INCLUDES_INDUSTRY = "includes industry"
NOT_COMPARABLE = (PEAK_RATING, PERSONAL_HEATING, NO_MODEL_EQUIVALENT)

# Model technologies compared, by suffix of the Status heat carrier names
# (e.g. "residential urban decentral air heat pump"). Air- and ground-source
# heat pumps are combined: the model assigns them by location (urban/rural),
# not by heat source.
COMPARISON_GROUPS = {
    "air heat pump": "heat pump",
    "ground heat pump": "heat pump",
    "oil boiler": "oil boiler",
    "gas boiler": "gas boiler",
    "resistive heater": "resistive heater",
    "biomass boiler": "biomass boiler",
}
# Reference sector -> model sector. Equipment statistics that combine services
# and industry are compared with services and flagged.
COMPARISON_SECTORS = {
    "residential": "residential",
    "services": "services",
    "services_industry": "services",
}
_STATUS_CARRIER = re.compile(
    r"^(residential|services)\b.*\b(" + "|".join(COMPARISON_GROUPS) + r")$"
)


def stock_from_shipments(shipments, mean_lifetime, reference_year, shape=2.0):
    """
    Units in use in ``reference_year`` from annual shipments.

    Uses a Weibull survival curve with the given mean lifetime (years).

    Parameters
    ----------
    shipments : pd.Series
        Annual unit shipments indexed by year.
    mean_lifetime : float
        Mean equipment lifetime in years.
    reference_year : int
        Year of the stock.
    shape : float
        Weibull shape parameter.
    """
    survival = weibull_survival(
        reference_year - shipments.index.to_numpy(), mean_lifetime, shape
    )
    return float((shipments.to_numpy() * survival).sum())


def weibull_survival(age, mean_lifetime, shape=2.0):
    """Share of units still in use at ``age`` years (Weibull, given mean)."""
    scale = mean_lifetime / gamma(1 + 1 / shape)
    return np.exp(-((np.clip(np.asarray(age, dtype=float), 0, None) / scale) ** shape))


def surviving_share(
    mean_lifetime, reference_year, year, shape=2.0, shipments=None, max_age=100
):
    """
    Share of the ``reference_year`` stock still in use in ``year``.

    No units installed after ``reference_year`` are counted. The age
    structure of the stock comes from annual ``shipments`` (pd.Series indexed
    by year) where available; otherwise constant annual installations over
    ``max_age`` years are assumed (steady state).
    """
    if year < reference_year:
        raise ValueError(f"Year {year} is before the stock year {reference_year}.")

    if shipments is None:
        vintages = np.arange(reference_year - max_age, reference_year + 1)
        weights = np.ones(len(vintages))
    else:
        shipments = shipments[shipments.index <= reference_year]
        vintages, weights = shipments.index.to_numpy(), shipments.to_numpy()

    def stock(in_year):
        return (
            weights * weibull_survival(in_year - vintages, mean_lifetime, shape)
        ).sum()

    return float(stock(year) / stock(reference_year))


def missing_row(reference_year, geography, sector, end_use, technology, model_tech):
    """
    Row for a technology without source data.

    Capacities are left empty (unknown), not set to zero.
    """
    return dict(
        reference_year=reference_year,
        geography=geography,
        geography_level="national",
        sector=sector,
        end_use=end_use,
        technology=technology,
        model_technology=model_tech,
        operating_mode=HEATING,
        data_basis=MISSING,
        coverage_flag=NO_DATA,
        notes="no source found; capacity unknown, not zero",
    )


def model_capacities(status_table):
    """
    Model heating capacities by sector and comparison group from the Status
    table ``heat_statistics_by_carrier.csv``.

    District heating (``urban central``) and non-production rows are left
    out.

    Returns
    -------
    pd.DataFrame
        Index (sector, group); columns model_input_gw, model_thermal_gw.
    """
    status = pd.read_csv(status_table)
    status = status[status.category == "production"]
    match = status.carrier.str.extract(_STATUS_CARRIER)
    status = status.assign(sector=match[0], group=match[1].map(COMPARISON_GROUPS))
    status = status.dropna(subset=["sector", "group"])
    return (
        status.groupby(["sector", "group"])[["input_capacity_mw", "heat_capacity_mw"]]
        .sum()
        .div(1e3)
        .rename(
            columns={
                "input_capacity_mw": "model_input_gw",
                "heat_capacity_mw": "model_thermal_gw",
            }
        )
    )


def _coverage_notes(rows):
    """Coverage notes for the reference rows of one sector and group."""
    notes = []
    missing = rows[rows.data_basis == MISSING].technology.unique()
    if len(missing):
        notes.append("missing: " + ", ".join(missing))
    excluded = rows[rows.coverage_flag.str.contains("not comparable")]
    if not excluded.empty:
        notes.append("excluded: " + ", ".join(excluded.technology.unique()))
    if rows.coverage_flag.str.contains(INCLUDES_INDUSTRY).any():
        notes.append("reference includes industry")
    return "; ".join(notes)


def compare_with_status(stock, status_table):
    """
    National reference capacities vs. model capacities, by sector and
    technology group, on the input and the thermal side.

    Rows flagged as not comparable or without a model equivalent are left
    out of the reference totals and listed in ``coverage``. Groups with only
    missing reference rows have an empty reference (unknown), not zero.
    """
    ref = stock[stock.geography_level == "national"].copy()
    ref["group"] = ref.model_technology.map(COMPARISON_GROUPS)
    ref["sector"] = ref.sector.map(COMPARISON_SECTORS)
    ref = ref.dropna(subset=["group", "sector"])

    included = ref[~ref.coverage_flag.str.contains("not comparable")]
    columns = [
        c for c in STOCK_COLUMNS if c.startswith(("input_capacity", "thermal_capacity"))
    ]
    reference = included.groupby(["sector", "group"])[columns].sum(min_count=1).div(1e3)
    reference.columns = ["reference_" + c.replace("_mw", "_gw") for c in columns]
    coverage = ref.groupby(["sector", "group"]).apply(
        _coverage_notes, include_groups=False
    )

    table = model_capacities(status_table).join(reference, how="outer")
    table["coverage"] = coverage.reindex(table.index).fillna("")
    total = table.drop(columns="coverage").groupby("group").sum(min_count=1)
    total["coverage"] = (
        ref.groupby("group")
        .apply(_coverage_notes, include_groups=False)
        .reindex(total.index)
        .fillna("")
    )
    total.index = pd.MultiIndex.from_product([["total"], total.index])
    table = pd.concat([table, total])
    table["thermal_ratio"] = (
        table.reference_thermal_capacity_gw / table.model_thermal_gw
    )
    table.index.names = ["sector", "group"]
    return table


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--stock", required=True, help="heating_stock.csv")
    parser.add_argument(
        "--status", required=True, help="Status heat_statistics_by_carrier.csv"
    )
    parser.add_argument("--output", help="CSV file for the comparison table")
    args = parser.parse_args()

    comparison = compare_with_status(pd.read_csv(args.stock), args.status)
    if args.output:
        comparison.to_csv(args.output)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 20)
    print(comparison.round(2))

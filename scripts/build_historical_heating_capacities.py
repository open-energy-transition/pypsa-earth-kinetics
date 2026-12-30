# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Distribute a historical heating equipment stock to the model nodes.

The stock is a table in the schema of
``custom_datasets.heating_stock.STOCK_COLUMNS`` (one per country, e.g. the
``heating_stock`` custom dataset). The output gives, for every node, sector
and model heating technology, the capacity the stock implies, as a lower
bound and, where known, an upper bound.

Bounds
------
Each stock row is classified by its ``coverage_flag``:

- accepted (``accepted_coverage``, by default ``comparable``): counts towards
  the lower and the upper bound;
- other rows with data (e.g. ``not comparable: peak rating``, ``includes
  industry``): the equipment exists but its rating or scope differs, so it
  counts towards the upper bound only;
- rows without data (``data_basis`` ``missing``): the upper bound of the
  sector and technology is unknown;
- rows without a model technology, flagged ``no model equivalent`` or with
  ``operating_mode`` ``cooling``: left out.

A sector and technology is ``complete`` when all its rows are accepted; then
both bounds are equal.

Later years
-----------
For a planning horizon after the stock year, capacities are multiplied by the
share of the stock still in use (``survival.csv`` of the dataset). Units
installed after the stock year are not part of it.

Spatial allocation
------------------
National rows are distributed to the nodes of the country in proportion to
the annual heat demand of their sector and end use (space, water). Where the
stock has regional rows (``geography_level`` ``region``) and the dataset has
an ``areas.csv`` mapping GADM areas to these regions, regional rows are used
instead: each region's capacity goes to the nodes overlapping it, in
proportion to heat demand times the share of the node's population in the
region (population of the GADM areas, split by overlapping area). Totals of
each row are preserved.

Outputs
-------
CSV with one row per node, sector, technology and estimate (central, low,
high):

- ``lower_thermal_mw``, ``lower_input_mw``: rated thermal output and input
  capacity of the accepted rows.
- ``upper_thermal_mw``, ``upper_input_mw``: all rows with data; empty if the
  upper bound is unknown.
- ``complete``: all rows of the sector and technology are accepted.
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from _helpers import configure_logging, create_logger

logger = create_logger(__name__)

# Stock sectors -> model sectors. Statistics combining services and industry
# are compared with services (and flagged "includes industry").
MODEL_SECTORS = {
    "residential": "residential",
    "services": "services",
    "services_industry": "services",
}

# Stock model technologies -> technologies on the model heat buses. Air- and
# ground-source heat pumps are combined: the model assigns them by location
# (urban, rural), not by heat source.
TECHNOLOGY_GROUPS = {
    "air heat pump": "heat pump",
    "ground heat pump": "heat pump",
    "gas boiler": "gas boiler",
    "oil boiler": "oil boiler",
    "biomass boiler": "biomass boiler",
    "resistive heater": "resistive heater",
    "solar thermal": "solar thermal",
}

ESTIMATES = {"central": "", "low": "_low", "high": "_high"}
MISSING = "missing"
LEFT_OUT_FLAGS = ("no model equivalent",)
COOLING = "cooling"

# Row roles
LOWER = "lower"  # accepted: lower and upper bound
UPPER = "upper"  # data, not accepted: upper bound only
UNKNOWN = "unknown"  # no data: upper bound unknown
LEFT_OUT = "left out"

OUTPUT_COLUMNS = [
    "node",
    "country",
    "sector",
    "technology",
    "estimate",
    "lower_thermal_mw",
    "lower_input_mw",
    "upper_thermal_mw",
    "upper_input_mw",
    "complete",
    "stock_year",
    "year",
]


def _flags(flag):
    return [f.strip() for f in str(flag).split(";") if f.strip()]


def classify(stock, accepted_coverage):
    """
    Add model ``sector``, ``technology_group``, ``country`` and the ``role``
    of each stock row in the capacity bounds.
    """
    stock = stock.copy()
    accepted = set(accepted_coverage)

    stock["model_sector"] = stock.sector.map(MODEL_SECTORS)
    stock["technology_group"] = stock.model_technology.map(TECHNOLOGY_GROUPS)
    stock["country"] = stock.geography.str[:2]
    if "operating_mode" not in stock:
        stock["operating_mode"] = "heating"
    stock["operating_mode"] = stock.operating_mode.fillna("heating")

    def role(row):
        flags = _flags(row.coverage_flag)
        if (
            pd.isna(row.technology_group)
            or pd.isna(row.model_sector)
            or row.operating_mode == COOLING
            or any(f in LEFT_OUT_FLAGS for f in flags)
        ):
            return LEFT_OUT
        if row.data_basis == MISSING or pd.isna(row.thermal_capacity_mw):
            return UNKNOWN
        if flags and set(flags) <= accepted:
            return LOWER
        return UPPER

    stock["role"] = stock.apply(role, axis=1)
    return stock


def coverage(national):
    """
    Coverage of each country, sector and technology from the national rows:
    ``complete`` (all rows accepted) and ``upper_known`` (no rows without
    data).
    """
    rows = national[national.role != LEFT_OUT]
    keys = ["country", "model_sector", "technology_group"]
    return rows.groupby(keys).role.agg(
        complete=lambda r: (r == LOWER).all(),
        upper_known=lambda r: ~(r == UNKNOWN).any(),
    )


def apply_survival(stock, survival, year):
    """
    Capacities of the stock still in use in ``year``.

    ``survival`` gives the surviving share per technology and year, with low
    and high variants applied to the low and high capacities.
    """
    stock_year = stock.reference_year.unique()
    if len(stock_year) != 1:
        raise ValueError(f"Stock covers several years: {stock_year}.")
    stock_year = int(stock_year[0])

    if year < stock_year:
        raise ValueError(
            f"Planning horizon {year} is before the stock year {stock_year}."
        )
    if year == stock_year:
        return stock

    if survival is None:
        raise ValueError(
            f"No survival table for planning horizon {year} after stock year "
            f"{stock_year}."
        )

    shares = survival[survival.year == year].set_index("technology")
    needed = stock.loc[stock.role.isin([LOWER, UPPER]), "technology"].unique()
    missing = sorted(set(needed) - set(shares.index))
    if missing:
        raise ValueError(f"No surviving share in {year} for: {missing}.")

    stock = stock.copy()
    for suffix in ESTIMATES.values():
        share = stock.technology.map(shares[f"surviving_share{suffix}"])
        for kind in ("thermal", "input"):
            column = f"{kind}_capacity{suffix}_mw"
            stock[column] = stock[column] * share
    return stock


def demand_weights(heat_demand):
    """
    Annual heat demand by node for each (sector, end use), with ``space and
    water`` as their sum.
    """
    totals = heat_demand.sum()
    weights = {}
    for sector in ("residential", "services"):
        space = totals.get(f"{sector} space")
        water = totals.get(f"{sector} water")
        if space is None or water is None:
            raise ValueError(f"No {sector} space and water heat demand.")
        weights[sector, "space"] = space
        weights[sector, "water"] = water
        weights[sector, "space and water"] = space.add(water, fill_value=0)
    return weights


def area_population(regions, gadm_shapes, areas):
    """
    Population of each node in each stock region (``areas.geography``).

    GADM area populations are split between nodes by overlapping area.

    Returns
    -------
    pd.DataFrame
        Index node, columns stock regions.
    """
    gadm = gadm_shapes.merge(
        areas[["gadm_id", "geography"]], left_on="GADM_ID", right_on="gadm_id"
    )
    unmapped = sorted(
        set(gadm_shapes.GADM_ID[gadm_shapes.country.isin(areas.country)])
        - set(areas.gadm_id)
    )
    if unmapped:
        raise ValueError(f"GADM areas without a stock region: {unmapped}.")

    crs = "EPSG:6933"  # equal area
    gadm = gadm.to_crs(crs)
    gadm["gadm_area"] = gadm.area
    pieces = gpd.overlay(
        regions[["name", "geometry"]].to_crs(crs),
        gadm[["gadm_id", "geography", "pop", "gadm_area", "geometry"]],
        how="intersection",
        keep_geom_type=True,
    )
    pieces["population"] = pieces["pop"] * pieces.area / pieces.gadm_area
    return pieces.pivot_table(
        index="name", columns="geography", values="population", aggfunc="sum"
    ).fillna(0.0)


def _distribute(total, weights):
    """Distribute ``total`` (Series of capacity columns) by node ``weights``."""
    if weights.sum() <= 0:
        return None
    share = weights / weights.sum()
    return pd.DataFrame(np.outer(share, total), index=share.index, columns=total.index)


def allocate(stock, weights, node_country, area_pop=None):
    """
    Distribute the capacity of the classified stock rows to nodes.

    Returns
    -------
    pd.DataFrame
        One row per node and stock row (national row index ``row``), with
        the capacity columns of the stock.
    """
    capacity = [c for c in stock if c.endswith("_mw")]
    national = stock[
        (stock.geography_level == "national") & stock.role.isin([LOWER, UPPER])
    ]
    regional = stock[stock.geography_level == "region"]
    key = ["country", "sector", "end_use", "technology", "model_carrier"]

    parts = []
    for index, row in national.iterrows():
        nodes = node_country.index[node_country.eq(row.country)]
        if nodes.empty:
            raise ValueError(f"No nodes for stock country {row.country}.")
        weight = weights[row.model_sector, row.end_use].reindex(nodes).fillna(0.0)

        regions = pd.DataFrame()
        if area_pop is not None:
            match = (regional[key] == row[key]).all(axis=1)
            regions = regional[match]

        national_total = row[capacity].astype(float)
        if regions.empty:
            part = _distribute(national_total, weight)
            if part is None:
                raise ValueError(
                    f"No {row.model_sector} {row.end_use} heat demand in "
                    f"{row.country} to distribute {row.technology}."
                )
        else:
            regional_total = regions[capacity].sum()
            scale = national_total.div(regional_total).replace(
                [np.inf, -np.inf], np.nan
            )
            if (scale.dropna() - 1).abs().gt(0.01).any():
                logger.warning(
                    f"Regional rows of {row.technology} ({row.model_carrier}) "
                    f"differ from the national total; scaled to it."
                )
            pop = area_pop.reindex(nodes).fillna(0.0)
            node_pop = pop.sum(axis=1)
            part = pd.DataFrame(0.0, index=nodes, columns=capacity)
            unplaced = pd.Series(0.0, index=capacity)
            for _, region in regions.iterrows():
                total = region[capacity].astype(float) * scale.fillna(1.0)
                in_region = (
                    pop.get(region.geography, pd.Series(0.0, index=nodes))
                    .div(node_pop)
                    .fillna(0.0)
                )
                region_part = _distribute(total, weight * in_region)
                if region_part is None:
                    logger.warning(
                        f"No node in {region.geography} for {row.technology}; "
                        "its capacity is distributed nationally."
                    )
                    unplaced += total.fillna(0.0)
                else:
                    part += region_part.fillna(0.0)
            if unplaced.gt(0).any():
                part += _distribute(unplaced, weight).fillna(0.0)
            part.loc[:, national_total.index[national_total.isna()]] = np.nan

        part = part.rename_axis("node").reset_index()
        part["row"] = index
        parts.append(part)

    if not parts:
        return pd.DataFrame(columns=["node", "row", *capacity])
    return pd.concat(parts, ignore_index=True)


def summarise(stock, allocated, year):
    """Lower and upper bounds by node, sector and technology."""
    cover = coverage(stock[stock.geography_level == "national"])
    rows = allocated.join(
        stock[
            ["country", "model_sector", "technology_group", "role", "reference_year"]
        ],
        on="row",
    )

    records = []
    for estimate, suffix in ESTIMATES.items():
        thermal, inputs = f"thermal_capacity{suffix}_mw", f"input_capacity{suffix}_mw"
        keys = ["node", "country", "model_sector", "technology_group"]
        lower = (
            rows[rows.role == LOWER]
            .groupby(keys)[[thermal, inputs]]
            .sum(min_count=1)
            .reindex(rows.groupby(keys).size().index)
            .fillna(0.0)
        )
        upper = rows.groupby(keys)[[thermal, inputs]].sum(min_count=1)
        table = pd.DataFrame(
            {
                "lower_thermal_mw": lower[thermal],
                "lower_input_mw": lower[inputs],
                "upper_thermal_mw": upper[thermal],
                "upper_input_mw": upper[inputs],
            }
        )
        table["estimate"] = estimate
        records.append(table.reset_index())

    table = pd.concat(records, ignore_index=True)
    flags = cover.reindex(
        pd.MultiIndex.from_frame(table[["country", "model_sector", "technology_group"]])
    )
    table["complete"] = flags.complete.to_numpy().astype(bool)
    unknown = ~flags.upper_known.to_numpy().astype(bool)
    table.loc[unknown, ["upper_thermal_mw", "upper_input_mw"]] = np.nan
    table["stock_year"] = int(stock.reference_year.iloc[0])
    table["year"] = year
    table = table.rename(
        columns={"model_sector": "sector", "technology_group": "technology"}
    )
    return table[OUTPUT_COLUMNS].sort_values(
        ["country", "sector", "technology", "estimate", "node"]
    )


def log_coverage(stock):
    """Log what the bounds of each sector and technology are based on."""
    national = stock[stock.geography_level == "national"]
    for (country, sector, technology), rows in national[
        national.role != LEFT_OUT
    ].groupby(["country", "model_sector", "technology_group"]):
        parts = {
            role: ", ".join(sorted(rows.technology[rows.role == role].unique()))
            for role in (LOWER, UPPER, UNKNOWN)
        }
        logger.info(
            f"{country} {sector} {technology}: lower bound from [{parts[LOWER]}]; "
            f"upper bound adds [{parts[UPPER]}]; no data for [{parts[UNKNOWN]}]"
        )
    left_out = national[national.role == LEFT_OUT]
    if not left_out.empty:
        logger.info(
            "Left out (no model heating equipment): "
            + ", ".join(sorted(left_out.technology.unique()))
        )


def build_historical_heating_capacities(
    stock,
    survival,
    heat_demand,
    regions,
    year,
    accepted_coverage=("comparable",),
    gadm_shapes=None,
    areas=None,
):
    """
    Lower and upper heating capacity bounds by node from a heating stock.

    Parameters
    ----------
    stock : pd.DataFrame
        Stock table (``STOCK_COLUMNS``), one or several countries.
    survival : pd.DataFrame or None
        Surviving share by technology and year; needed if ``year`` is after
        the stock year.
    heat_demand : pd.DataFrame
        Heat demand profiles with columns (``"{sector} {end use}"``, node).
    regions : gpd.GeoDataFrame
        Onshore regions of the nodes (``name``, ``country``, geometry).
    year : int
        Planning horizon.
    accepted_coverage : list of str
        Coverage flags accepted for the lower bound.
    gadm_shapes, areas : optional
        GADM shapes (``GADM_ID``, ``country``, ``pop``) and the mapping of
        GADM areas to stock regions (``gadm_id``, ``geography``). Without
        them, national rows are used.
    """
    stock = classify(stock, accepted_coverage)
    log_coverage(stock)

    parts = []
    for country, country_stock in stock.groupby("country"):
        country_survival = None
        if survival is not None:
            country_survival = survival[survival.country == country]
        parts.append(apply_survival(country_stock, country_survival, year))
    stock = pd.concat(parts)

    weights = demand_weights(heat_demand)
    node_country = regions.set_index("name").country

    area_pop = None
    if gadm_shapes is not None and areas is not None and not areas.empty:
        areas = areas.assign(country=areas.gadm_id.str[:2])
        area_pop = area_population(regions, gadm_shapes, areas)

    allocated = allocate(stock, weights, node_country, area_pop)
    return summarise(stock, allocated, year)


def read_dataset(paths, filename):
    """Concatenate ``filename`` of each dataset directory that has it."""
    tables = []
    for path in paths:
        file = Path(path) / filename
        if file.exists():
            table = pd.read_csv(file)
            table["country"] = Path(path).name
            tables.append(table)
    return pd.concat(tables, ignore_index=True) if tables else None


if __name__ == "__main__":
    if "snakemake" not in globals():
        from _helpers import mock_snakemake

        snakemake = mock_snakemake(
            "build_historical_heating_capacities",
            simpl="",
            clusters="10",
            planning_horizons="2023",
        )

    configure_logging(snakemake)

    options = snakemake.params.options
    year = int(snakemake.wildcards.planning_horizons)

    stock = read_dataset(snakemake.input.stock, "heating_stock.csv")
    if stock is None:
        raise FileNotFoundError("No heating_stock.csv in the stock datasets.")
    stock = stock.drop(columns="country")
    survival = read_dataset(snakemake.input.stock, "survival.csv")

    areas = None
    if options.get("regional", True) and snakemake.input.get("areas"):
        areas = pd.concat(
            [pd.read_csv(path) for path in snakemake.input.areas], ignore_index=True
        )

    capacities = build_historical_heating_capacities(
        stock=stock,
        survival=survival,
        heat_demand=pd.read_csv(
            snakemake.input.heat_demand, index_col=0, header=[0, 1], parse_dates=True
        ),
        regions=gpd.read_file(snakemake.input.regions_onshore),
        year=year,
        accepted_coverage=options.get("accepted_coverage", ["comparable"]),
        gadm_shapes=(
            gpd.read_file(snakemake.input.gadm_shapes) if areas is not None else None
        ),
        areas=areas,
    )
    capacities.to_csv(snakemake.output.capacities, index=False)

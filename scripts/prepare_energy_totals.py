# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
import logging

from _helpers import read_csv_nafix

_logger = logging.getLogger(__name__)


def get(item, investment_year=None):
    """
    Check whether item depends on investment year.
    """
    if isinstance(item, dict):
        return item[investment_year]
    else:
        return item


def calculate_end_values(df):
    return (1 + df) ** no_years


def fill_country_data(df, country, default_key="DEFAULT", label="", logger=_logger):
    if country not in df.index:
        df.loc[country] = df.loc[default_key]
        logger.warning(f"No {label} data for {country} — using default data instead.")
    else:
        df.loc[country] = df.loc[country].fillna(df.loc[default_key])


if __name__ == "__main__":
    if "snakemake" not in globals():
        from _helpers import mock_snakemake

        snakemake = mock_snakemake(
            "prepare_energy_totals",
            simpl="",
            clusters="4",
            planning_horizons=2030,
        )

    countries = snakemake.params.countries
    # countries = ["NG", "BJ"]
    investment_year = int(snakemake.wildcards.planning_horizons)
    demand_sc = snakemake.params.demand_scenario

    base_energy_totals = read_csv_nafix(snakemake.input.unsd_paths, index_col=0)
    growth_factors_cagr = read_csv_nafix(
        snakemake.input.growth_factors_cagr, index_col=0
    )
    efficiency_gains_cagr = read_csv_nafix(
        snakemake.input.efficiency_gains_cagr, index_col=0
    )
    fuel_shares = read_csv_nafix(snakemake.input.fuel_shares, index_col=0)
    district_heating = read_csv_nafix(snakemake.input.district_heating, index_col=0)

    no_years = int(snakemake.wildcards.planning_horizons) - int(
        snakemake.params.base_year
    )

    # Older custom CAGR tables may not contain the newly represented fuels.
    # A missing projection assumption leaves their historical demand unchanged.
    for rates in (growth_factors_cagr, efficiency_gains_cagr):
        for carrier in ("agriculture gas", "agriculture coal"):
            if carrier not in rates.columns:
                rates[carrier] = 0.0
            else:
                rates[carrier] = (
                    rates[carrier].fillna(rates[carrier].loc["DEFAULT"]).fillna(0.0)
                )

    for country in countries:
        fill_country_data(efficiency_gains_cagr, country, label="efficiency gains CAGR")
        fill_country_data(growth_factors_cagr, country, label="growth factors CAGR")
        fill_country_data(fuel_shares, country, label="fuel share")
        fill_country_data(district_heating, country, label="heating")

    growth_factors = calculate_end_values(growth_factors_cagr)
    efficiency_gains = calculate_end_values(efficiency_gains_cagr)

    efficiency_gains = efficiency_gains[efficiency_gains.index.isin(countries)]
    fuel_shares = fuel_shares[fuel_shares.index.isin(countries)]
    district_heating = district_heating[district_heating.index.isin(countries)]
    growth_factors = growth_factors[growth_factors.index.isin(countries)]

    options = snakemake.params.sector_options

    fuel_cell_share = get(
        options["land_transport_fuel_cell_share"],
        demand_sc + "_" + str(investment_year),
    )
    electric_share = get(
        options["land_transport_electric_share"], demand_sc + "_" + str(investment_year)
    )

    hydrogen_shipping_share = get(
        options["shipping_hydrogen_share"], demand_sc + "_" + str(investment_year)
    )

    energy_totals = (
        base_energy_totals
        * efficiency_gains.loc[countries]
        * growth_factors.loc[countries]
    )

    # Preserve separate waste demand using the corresponding biomass trends.
    for sector in ("residential", "services", "agriculture", "other"):
        column = f"{sector} waste"
        proxy = f"{sector} biomass"
        if column in base_energy_totals:
            energy_totals[column] = (
                base_energy_totals[column]
                * efficiency_gains.get(proxy, 1.0)
                * growth_factors.get(proxy, 1.0)
            )

    # Residential
    efficiency_heat_oil_to_elec = snakemake.params.sector_options[
        "efficiency_heat_oil_to_elec"
    ]
    efficiency_heat_biomass_to_elec = snakemake.params.sector_options[
        "efficiency_heat_biomass_to_elec"
    ]
    efficiency_heat_gas_to_elec = snakemake.params.sector_options[
        "efficiency_heat_gas_to_elec"
    ]

    energy_totals["electricity residential space"] = (
        base_energy_totals["total residential space"]
        + (
            fuel_shares["biomass to elec heat share"]
            * fuel_shares["biomass residential heat share"]
            * (fuel_shares["space to water heat share"])
            * base_energy_totals["residential biomass"]
            * efficiency_heat_biomass_to_elec
        )
        + (
            fuel_shares["oil to elec heat share"]
            * fuel_shares["oil residential heat share"]
            * (fuel_shares["space to water heat share"])
            * base_energy_totals["residential oil"]
            * efficiency_heat_oil_to_elec
        )
        + (
            fuel_shares["gas to elec heat share"]
            * fuel_shares["gas residential heat share"]
            * (fuel_shares["space to water heat share"])
            * base_energy_totals["residential gas"]
            * efficiency_heat_gas_to_elec
        )
    )

    energy_totals["electricity residential water"] = (
        base_energy_totals["total residential water"]
        + (
            fuel_shares["biomass to elec heat share"]
            * fuel_shares["biomass residential heat share"]
            * (1 - fuel_shares["space to water heat share"])
            * base_energy_totals["residential biomass"]
            * efficiency_heat_biomass_to_elec
        )
        + (
            fuel_shares["oil to elec heat share"]
            * fuel_shares["oil residential heat share"]
            * (1 - fuel_shares["space to water heat share"])
            * base_energy_totals["residential oil"]
            * efficiency_heat_oil_to_elec
        )
        + (
            fuel_shares["gas to elec heat share"]
            * fuel_shares["gas residential heat share"]
            * (1 - fuel_shares["space to water heat share"])
            * base_energy_totals["residential gas"]
            * efficiency_heat_gas_to_elec
        )
    )

    energy_totals["residential heat oil"] = (
        base_energy_totals["residential oil"]
        * fuel_shares["oil residential heat share"]
        * (1 - fuel_shares["oil to elec heat share"])
        * efficiency_gains["residential heat oil"]
        * growth_factors["residential heat oil"]
    )

    energy_totals["residential oil"] = (
        base_energy_totals["residential oil"]
        * (1 - fuel_shares["oil residential heat share"])
        * (1 - fuel_shares["oil to elec share"])
        * efficiency_gains["residential oil"]
        * growth_factors["residential oil"]
    )

    energy_totals["residential heat biomass"] = (
        base_energy_totals["residential biomass"]
        * fuel_shares["biomass residential heat share"]
        * (1 - fuel_shares["biomass to elec heat share"])
        * efficiency_gains["residential heat biomass"]
        * growth_factors["residential heat biomass"]
    )

    energy_totals["residential biomass"] = (
        base_energy_totals["residential biomass"]
        * (1 - fuel_shares["biomass residential heat share"])
        * (1 - fuel_shares["biomass to elec share"])
        * efficiency_gains["residential biomass"]
        * growth_factors["residential biomass"]
    )

    energy_totals["residential heat gas"] = (
        base_energy_totals["residential gas"]
        * fuel_shares["gas residential heat share"]
        * (1 - fuel_shares["gas to elec heat share"])
        * efficiency_gains["residential heat gas"]
        * growth_factors["residential heat gas"]
    )

    energy_totals["residential gas"] = (
        base_energy_totals["residential gas"]
        * (1 - fuel_shares["gas residential heat share"])
        * (1 - fuel_shares["gas to elec share"])
        * efficiency_gains["residential gas"]
        * growth_factors["residential gas"]
    )

    energy_totals["total residential space"] = energy_totals[
        "electricity residential space"
    ] + (
        energy_totals["residential heat oil"]
        + energy_totals["residential heat biomass"]
        + energy_totals["residential heat gas"]
    ) * (
        fuel_shares["space to water heat share"]
    )

    energy_totals["total residential water"] = energy_totals[
        "electricity residential water"
    ] + (
        energy_totals["residential heat oil"]
        + energy_totals["residential heat biomass"]
        + energy_totals["residential heat gas"]
    ) * (
        1 - fuel_shares["space to water heat share"]
    )

    energy_totals["electricity residential"] = (
        energy_totals["electricity residential"]
        + (
            fuel_shares["oil to elec share"]
            * (1 - fuel_shares["oil residential heat share"])
            * base_energy_totals["residential oil"]
        )
        + (
            fuel_shares["biomass to elec share"]
            * (1 - fuel_shares["biomass residential heat share"])
            * base_energy_totals["residential biomass"]
        )
        + (
            fuel_shares["gas to elec share"]
            * (1 - fuel_shares["gas residential heat share"])
            * base_energy_totals["residential gas"]
        )
    )

    # Allocate projected final energy to heating and other end uses.
    heat_shares = read_csv_nafix(snakemake.input.heat_end_use_shares)

    # Require a complete and unique set of fuel shares per country and sector.
    required_fuels = {"electricity", "gas", "oil", "biomass"}

    if heat_shares.duplicated(["country", "sector", "fuel"]).any():
        raise ValueError("Duplicate heat end-use shares.")

    for (country, sector), rows in heat_shares.groupby(["country", "sector"]):
        if sector not in {"residential", "services"}:
            raise ValueError(f"Unsupported heat sector: {sector}")

        if set(rows.fuel) != required_fuels:
            raise ValueError(f"Incomplete heat end-use shares: {country}, {sector}")

    for row in heat_shares.itertuples(index=False):
        country, sector, fuel = row.country, row.sector, row.fuel

        if country not in countries:
            continue

        space_share = row.space_share
        water_share = row.water_share

        if not (
            0 <= space_share <= 1
            and 0 <= water_share <= 1
            and space_share + water_share <= 1
        ):
            raise ValueError(f"Invalid heat end-use shares: {row}")

        if sector == "residential" and fuel == "electricity":
            total = energy_totals.at[country, "electricity residential"]
        else:
            total = energy_totals.at[country, f"{sector} {fuel}"]
            legacy_heat_column = f"{sector} heat {fuel}"
            if legacy_heat_column in energy_totals.columns:
                total += energy_totals.at[country, legacy_heat_column]

        energy_totals.at[country, f"final {sector} space {fuel}"] = total * space_share
        energy_totals.at[country, f"final {sector} water {fuel}"] = total * water_share
        energy_totals.at[country, f"final {sector} other {fuel}"] = total * (
            1 - space_share - water_share
        )

    # Convert final heating energy into useful heat.
    for row in heat_shares.itertuples(index=False):
        country, sector, fuel = row.country, row.sector, row.fuel

        if country not in countries:
            continue

        for use in ("space", "water"):
            efficiency = getattr(row, f"{use}_efficiency")

            if not 0 < efficiency < float("inf"):
                raise ValueError(f"Invalid heating efficiency: {row}")

            energy_totals.at[country, f"useful {sector} {use} {fuel}"] = (
                energy_totals.at[country, f"final {sector} {use} {fuel}"] * efficiency
            )

    # Include purchased heat separately from electricity and fuel consumption.
    for (country, sector), rows in heat_shares.groupby(["country", "sector"]):
        if country not in countries:
            continue

        for use in ("space", "water"):
            column = f"total {sector} {use}"
            purchased = (
                base_energy_totals.at[country, column]
                * growth_factors.at[country, column]
                * efficiency_gains.at[country, column]
            )

            energy_totals.at[country, f"heat end use {sector}"] = 1
            # Preserve direct renewable heat separately from purchased heat.
            direct_total = 0.0
            for source in ("geothermal", "solar thermal"):
                share = base_energy_totals.at[
                    country, f"{sector} direct {source} share"
                ]
                direct = purchased * share
                energy_totals.at[country, f"direct {sector} {use} {source}"] = direct
                direct_total += direct

            energy_totals.at[country, f"purchased {sector} {use}"] = (
                purchased - direct_total
            )
            energy_totals.at[country, f"useful {sector} {use}"] = purchased + sum(
                energy_totals.at[country, f"useful {sector} {use} {fuel}"]
                for fuel in rows.fuel
            )

    # Road
    energy_totals["total road"] = (
        (1 - fuel_cell_share - electric_share)
        * efficiency_gains["total road ice"]
        * base_energy_totals["total road"]
        + fuel_cell_share
        * efficiency_gains["total road fcev"]
        * base_energy_totals["total road"]
        + electric_share
        * efficiency_gains["total road ev"]
        * base_energy_totals["total road"]
    ) * growth_factors["total road"]

    # Navigation
    energy_totals["total domestic navigation"] = (
        (1 - hydrogen_shipping_share)
        * efficiency_gains["total navigation oil"]
        * base_energy_totals["total domestic navigation"]
        + hydrogen_shipping_share
        * efficiency_gains["total navigation hydrogen"]
        * base_energy_totals["total domestic navigation"]
    ) * growth_factors["total domestic navigation"]

    energy_totals["total international navigation"] = (
        (1 - hydrogen_shipping_share)
        * efficiency_gains["total navigation oil"]
        * base_energy_totals["total international navigation"]
        + hydrogen_shipping_share
        * efficiency_gains["total navigation hydrogen"]
        * base_energy_totals["total international navigation"]
    ) * growth_factors["total international navigation"]

    energy_totals["district heat share"] = district_heating["current"]

    energy_totals["electricity services space"] = 0
    energy_totals["electricity services water"] = 0

    energy_totals.fillna(0).to_csv(snakemake.output.energy_totals)

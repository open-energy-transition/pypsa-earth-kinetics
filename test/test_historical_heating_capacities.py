# SPDX-FileCopyrightText: PyPSA-Earth and PyPSA-Eur Authors
# SPDX-License-Identifier: AGPL-3.0-or-later

import geopandas as gpd
import numpy as np
import pandas as pd
import prepare_sector_network as psn
import pypsa
import pytest
from build_historical_heating_capacities import (
    allocate,
    apply_survival,
    build_historical_heating_capacities,
    classify,
)
from custom_datasets.heating_stock import STOCK_COLUMNS, surviving_share
from shapely.geometry import box
from solve_network import (
    check_historical_heating_feasibility,
    report_heat_load_shedding,
    report_heat_storage_losses,
)

NODES = ["JP0 0", "JP0 1"]


def stock_row(**kwargs):
    row = dict.fromkeys(STOCK_COLUMNS)
    row.update(
        reference_year=2023,
        geography="JP",
        geography_level="national",
        sector="residential",
        end_use="space",
        model_carrier="gas",
        operating_mode="heating",
        data_basis="survey",
        coverage_flag="comparable",
    )
    row.update(kwargs)
    for kind in ("thermal", "input"):
        value = row.get(f"{kind}_capacity_mw")
        for suffix in ("_low", "_high"):
            key = f"{kind}_capacity{suffix}_mw"
            if row.get(key) is None and value is not None:
                row[key] = value
    return row


def stock_table():
    return pd.DataFrame(
        [
            # gas boiler: lower bound 100, upper bound 100 + 500 (peak rating)
            stock_row(
                technology="gas heater",
                model_technology="gas boiler",
                thermal_capacity_mw=100.0,
                input_capacity_mw=110.0,
            ),
            stock_row(
                technology="gas water heater",
                end_use="water",
                model_technology="gas boiler",
                thermal_capacity_mw=500.0,
                input_capacity_mw=550.0,
                coverage_flag="not comparable: peak rating",
            ),
            # biomass: complete
            stock_row(
                technology="wood stove",
                model_technology="biomass boiler",
                model_carrier="biomass",
                thermal_capacity_mw=10.0,
                thermal_capacity_low_mw=5.0,
                thermal_capacity_high_mw=20.0,
                input_capacity_mw=14.0,
            ),
            # heat pump: lower bound only (missing row)
            stock_row(
                technology="air conditioner",
                model_technology="air heat pump",
                model_carrier="electricity",
                operating_mode="reversible",
                thermal_capacity_mw=400.0,
                input_capacity_mw=100.0,
            ),
            stock_row(
                technology="ground-source heat pump",
                model_technology="ground heat pump",
                model_carrier=None,
                data_basis="missing",
                coverage_flag="no data",
            ),
            # left out
            stock_row(
                technology="gas engine heat pump",
                sector="services_industry",
                model_technology=None,
                thermal_capacity_mw=50.0,
                input_capacity_mw=40.0,
                coverage_flag="no model equivalent; includes industry",
            ),
        ]
    )


def heat_demand(space=(3.0, 1.0), water=(1.0, 1.0)):
    columns = pd.MultiIndex.from_tuples(
        [
            (f"{sector} {use}", node)
            for sector in ("residential", "services")
            for use in ("space", "water")
            for node in NODES
        ]
    )
    values = []
    for sector in ("residential", "services"):
        values += list(space) + list(water)
    return pd.DataFrame([values], columns=columns, index=pd.to_datetime(["2023-01-01"]))


def regions():
    return gpd.GeoDataFrame(
        {"name": NODES, "country": ["JP", "JP"]},
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
        crs="EPSG:4326",
    )


def test_surviving_share():
    assert surviving_share(14, 2023, 2023) == pytest.approx(1.0)
    shares = [surviving_share(14, 2023, year) for year in (2025, 2030, 2040)]
    assert all(a > b for a, b in zip(shares, shares[1:]))
    assert surviving_share(10, 2023, 2030) < surviving_share(20, 2023, 2030)

    # A young stock (recent shipments) survives longer than a steady state.
    young = pd.Series(1.0, index=range(2015, 2024))
    assert surviving_share(14, 2023, 2030, shipments=young) > shares[1]

    with pytest.raises(ValueError):
        surviving_share(14, 2023, 2020)


def test_classify_roles():
    stock = classify(stock_table(), ["comparable"])
    roles = stock.set_index("technology").role
    assert roles["gas heater"] == "lower"
    assert roles["gas water heater"] == "upper"
    assert roles["ground-source heat pump"] == "unknown"
    assert roles["gas engine heat pump"] == "left out"
    assert set(stock.technology_group.dropna()) == {
        "gas boiler",
        "biomass boiler",
        "heat pump",
    }

    cooling = stock_table().assign(operating_mode="cooling")
    assert (classify(cooling, ["comparable"]).role == "left out").all()


def test_bounds_and_national_allocation():
    capacities = build_historical_heating_capacities(
        stock_table(), None, heat_demand(), regions(), 2023
    )
    central = capacities[capacities.estimate == "central"]
    totals = central.groupby("technology")[
        ["lower_thermal_mw", "upper_thermal_mw"]
    ].sum(min_count=1)

    # Totals preserved; upper bound adds rows that are not comparable.
    assert totals.at["gas boiler", "lower_thermal_mw"] == pytest.approx(100)
    assert totals.at["gas boiler", "upper_thermal_mw"] == pytest.approx(600)
    assert totals.at["biomass boiler", "upper_thermal_mw"] == pytest.approx(10)
    assert np.isnan(totals.at["heat pump", "upper_thermal_mw"])
    complete = central.groupby("technology").complete.first()
    assert complete["biomass boiler"] and not complete["gas boiler"]

    # Space heating split 3:1 by space heat demand.
    gas = central[central.technology == "gas boiler"].set_index("node")
    assert gas.lower_thermal_mw.to_dict() == pytest.approx({"JP0 0": 75, "JP0 1": 25})

    low = capacities[
        (capacities.estimate == "low") & (capacities.technology == "biomass boiler")
    ]
    assert low.lower_thermal_mw.sum() == pytest.approx(5)


def test_regional_allocation_preserves_region_totals():
    stock = pd.DataFrame(
        [
            stock_row(
                technology="kerosene stove",
                model_technology="oil boiler",
                model_carrier="oil",
                thermal_capacity_mw=100.0,
                input_capacity_mw=100.0,
            ),
            stock_row(
                technology="kerosene stove",
                model_technology="oil boiler",
                model_carrier="oil",
                geography="JP North",
                geography_level="region",
                thermal_capacity_mw=80.0,
                input_capacity_mw=80.0,
            ),
            stock_row(
                technology="kerosene stove",
                model_technology="oil boiler",
                model_carrier="oil",
                geography="JP South",
                geography_level="region",
                thermal_capacity_mw=20.0,
                input_capacity_mw=20.0,
            ),
        ]
    )
    gadm = gpd.GeoDataFrame(
        {"GADM_ID": ["JP.1_1", "JP.2_1"], "country": ["JP", "JP"], "pop": [1.0, 1.0]},
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
        crs="EPSG:4326",
    )
    areas = pd.DataFrame(
        {"gadm_id": ["JP.1_1", "JP.2_1"], "geography": ["JP North", "JP South"]}
    )
    capacities = build_historical_heating_capacities(
        stock, None, heat_demand(), regions(), 2023, gadm_shapes=gadm, areas=areas
    )
    oil = capacities[capacities.estimate == "central"].set_index("node")
    assert oil.lower_thermal_mw.to_dict() == pytest.approx({"JP0 0": 80, "JP0 1": 20})

    # A region without nodes is distributed nationally, preserving the total.
    classified = classify(stock, ["comparable"])
    area_pop = pd.DataFrame({"JP North": [1.0, 1.0]}, index=NODES)
    allocated = allocate(
        classified,
        {("residential", "space"): pd.Series([3.0, 1.0], index=NODES)},
        pd.Series("JP", index=NODES),
        area_pop,
    )
    assert allocated.thermal_capacity_mw.sum() == pytest.approx(100)


def test_survival_in_later_years():
    stock = classify(stock_table(), ["comparable"])
    survival = pd.DataFrame(
        {
            "technology": stock.technology,
            "year": 2030,
            "surviving_share": 0.5,
            "surviving_share_low": 0.4,
            "surviving_share_high": 0.6,
        }
    )
    surviving = apply_survival(stock, survival, 2030).set_index("technology")
    assert surviving.at["gas heater", "thermal_capacity_mw"] == pytest.approx(50)
    assert surviving.at["wood stove", "thermal_capacity_low_mw"] == pytest.approx(2)

    assert apply_survival(stock, None, 2023).equals(stock)
    with pytest.raises(ValueError):
        apply_survival(stock, None, 2030)
    with pytest.raises(ValueError):
        apply_survival(stock, survival.iloc[:1], 2030)


def heat_network():
    n = pypsa.Network()
    n.set_snapshots(pd.date_range("2023-01-01", periods=2, freq="h"))
    n.add("Bus", "gas")
    n.add("Bus", "biomass")
    for node in NODES:
        n.add("Bus", node, carrier="AC")
        for system, load in (("rural", 1.0), ("urban decentral", 3.0)):
            bus = f"{node} residential {system} heat"
            n.add("Bus", bus, location=node, carrier=f"residential {system} heat")
            n.add("Load", bus, bus=bus, p_set=load)
            hp = "ground" if system == "rural" else "air"
            for name, bus0, efficiency in (
                (f"{hp} heat pump", node, [2.0, 4.0]),
                ("gas boiler", "gas", 0.9),
                ("biomass boiler", "biomass", 0.8),
            ):
                n.add(
                    "Link",
                    f"{node} residential {system} {name}",
                    bus0=bus0,
                    bus1=bus,
                    carrier=f"residential {system} {name}",
                    efficiency=efficiency,
                    p_nom_extendable=True,
                    capital_cost=1.0,
                )
    return n


def capacity_table(year=2023):
    rows = []
    for node in NODES:
        for technology, lower, lower_in, upper, upper_in, complete in (
            ("gas boiler", 90.0, 100.0, 180.0, 200.0, False),
            ("biomass boiler", 8.0, 10.0, 8.0, 10.0, True),
            ("heat pump", 400.0, 100.0, np.nan, np.nan, False),
        ):
            for estimate in ("central", "low", "high"):
                rows.append(
                    dict(
                        node=node,
                        country="JP",
                        sector="residential",
                        technology=technology,
                        estimate=estimate,
                        lower_thermal_mw=lower,
                        lower_input_mw=lower_in,
                        upper_thermal_mw=upper,
                        upper_input_mw=upper_in,
                        complete=complete,
                        stock_year=2023,
                        year=year,
                    )
                )
    return pd.DataFrame(rows)


def test_fixed_mode_converts_and_bounds():
    n = heat_network()
    psn.add_historical_heating_capacities(n, capacity_table(), {"mode": "fixed"}, 2023)
    links = n.links

    # Complete stock fixed; thermal output / link efficiency, split 1:3 by load.
    biomass = links.loc["JP0 0 residential urban decentral biomass boiler"]
    assert not biomass.p_nom_extendable
    assert biomass.p_nom == pytest.approx(8 * 0.75 / 0.8)

    # Partial stock: bounds, extendable.
    gas = links.loc["JP0 0 residential rural gas boiler"]
    assert gas.p_nom_extendable
    assert gas.p_nom_min == pytest.approx(90 * 0.25 / 0.9)
    assert gas.p_nom_max == pytest.approx(180 * 0.25 / 0.9)

    # Heat pumps: rated input; output capped at rated output (rated COP 4).
    hp = "JP0 0 residential urban decentral air heat pump"
    assert links.at[hp, "p_nom_min"] == pytest.approx(100 * 0.75)
    assert np.isinf(links.at[hp, "p_nom_max"])
    assert n.links_t.p_max_pu[hp].tolist() == pytest.approx([1.0, 1.0])
    n.links_t.efficiency[hp] = [2.0, 8.0]
    psn._limit_heat_pump_output(n, hp, 400.0, 100.0)
    assert n.links_t.p_max_pu[hp].tolist() == pytest.approx([1.0, 0.5])

    assert n.meta["historical_heating_capacities"]["mode"] == "fixed"


@pytest.mark.parametrize("mode", ["bounds", "min"])
def test_bound_modes(mode):
    n = heat_network()
    psn.add_historical_heating_capacities(n, capacity_table(), {"mode": mode}, 2023)
    biomass = n.links.loc["JP0 0 residential urban decentral biomass boiler"]
    assert biomass.p_nom_extendable
    assert biomass.p_nom_min == pytest.approx(8 * 0.75 / 0.8)
    expected = 8 * 0.75 / 0.8 if mode == "bounds" else np.inf
    assert biomass.p_nom_max == pytest.approx(expected)


def test_later_year_adds_existing_assets(tmp_path):
    n = heat_network()
    # Non-standard columns as found in solved PyPSA-Earth networks.
    n.links["reversed"] = False
    n.links["sector"] = "residential"
    psn.add_historical_heating_capacities(
        n, capacity_table(year=2030), {"mode": "fixed"}, 2030
    )
    name = "JP0 0 residential rural gas boiler"
    existing = n.links.loc[f"{name} existing"]
    assert not existing.p_nom_extendable
    assert existing.p_nom == pytest.approx(90 * 0.25 / 0.9)
    assert existing.build_year == 2023
    assert existing.carrier == n.links.at[name, "carrier"]
    assert n.links.at[name, "p_nom_extendable"]
    assert n.links.at[name, "p_nom_min"] == 0

    hp = "JP0 0 residential rural ground heat pump existing"
    assert n.links_t.efficiency[hp].tolist() == [2.0, 4.0]
    assert n.links["reversed"].dtype == bool
    assert existing.sector == "residential"
    n.export_to_netcdf(tmp_path / "network.nc")


def test_missing_assets_and_invalid_options():
    n = heat_network()
    n.remove("Link", n.links.index[n.links.carrier.str.endswith("biomass boiler")])
    with pytest.raises(ValueError, match="no such assets"):
        psn.add_historical_heating_capacities(n, capacity_table(), {}, 2023)

    with pytest.raises(ValueError, match="mode"):
        psn.add_historical_heating_capacities(
            heat_network(), capacity_table(), {"mode": "exact"}, 2023
        )
    with pytest.raises(ValueError, match="myopic"):
        psn.add_historical_heating_capacities(
            heat_network(), capacity_table(year=2030), {}, 2030, foresight="myopic"
        )
    with pytest.raises(ValueError, match="planning horizon"):
        psn.add_historical_heating_capacities(
            heat_network(), capacity_table(), {}, 2030
        )


def test_feasibility_check():
    n = heat_network()
    n.buses["country"] = "JP"
    n.snapshot_weightings.loc[:, :] = 1.0
    psn.add_historical_heating_capacities(n, capacity_table(), {"mode": "fixed"}, 2023)

    # Biomass fixed at 20 MW input in total: at most 40 MWh in two hours.
    n.meta["historical_heat_fuel_targets"] = {"JP": {"residential": {"biomass": 30e-6}}}
    check_historical_heating_feasibility(n)
    n.meta["historical_heat_fuel_targets"] = {"JP": {"residential": {"biomass": 50e-6}}}
    with pytest.raises(ValueError, match="biomass"):
        check_historical_heating_feasibility(n)

    # Extendable assets without upper bound are not checked.
    n.meta["historical_heat_fuel_targets"] = {
        "JP": {"residential": {"electricity": 1e6}}
    }
    check_historical_heating_feasibility(n)


def test_heat_diagnostics():
    n = heat_network()
    snapshots = n.snapshots
    bus = "JP0 0 residential rural heat"
    n.add("Generator", f"{bus} load shedding", bus=bus, carrier="load shedding")
    n.generators_t.p = pd.DataFrame(
        {f"{bus} load shedding": [2e6, 0.0]}, index=snapshots
    )
    shedding = report_heat_load_shedding(n)
    assert shedding["residential rural heat"] == pytest.approx(2.0)

    n.add(
        "Link",
        ["charger", "discharger"],
        bus0=bus,
        bus1=bus,
        carrier=[
            "residential rural water tanks charger",
            "residential rural water tanks discharger",
        ],
    )
    n.links_t.p0 = pd.DataFrame({"charger": [10e6, 0.0]}, index=snapshots)
    n.links_t.p1 = pd.DataFrame({"discharger": [-8e6, 0.0]}, index=snapshots)
    losses = report_heat_storage_losses(n)
    assert losses.at["residential", "loss_twh"] == pytest.approx(2.0)

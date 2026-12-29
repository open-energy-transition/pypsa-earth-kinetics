# SPDX-FileCopyrightText: PyPSA-Earth and PyPSA-Eur Authors
# SPDX-License-Identifier: AGPL-3.0-or-later

import pandas as pd
import prepare_sector_network as psn
import pypsa
import pytest


def test_align_historical_heating_efficiencies():
    n = pypsa.Network()
    n.add("Bus", ["JP0", "KR0"], country=["JP", "KR"], location=["JP0", "KR0"])
    n.add("Bus", "JP0 gas", carrier="gas", location="JP0")

    for node in ("JP0", "KR0"):
        for name in ("residential rural", "services urban decentral"):
            n.add("Bus", f"{node} {name} heat", carrier=f"{name} heat", location=node)
            n.add(
                "Link",
                f"{node} {name} gas boiler",
                bus0="JP0 gas",
                bus1=f"{node} {name} heat",
                carrier=f"{name} gas boiler",
                efficiency=0.97,
                capital_cost=0.97 * 100.0,
                p_nom=10.0 / 0.97,
            )

    columns = {
        "heat end use residential": 1,
        "heat end use services": 0,
    }
    for sector in ("residential", "services"):
        for fuel in ("gas", "oil", "biomass"):
            final = {"space": 10.0, "water": 30.0} if fuel == "gas" else {}
            for use in ("space", "water"):
                value = final.get(use, 0.0)
                columns[f"final {sector} {use} {fuel}"] = value
                columns[f"useful {sector} {use} {fuel}"] = value * (
                    0.85 if use == "space" else 0.78
                )
    energy_totals = pd.DataFrame(columns, index=["JP"])

    psn.align_historical_heating_efficiencies(n, energy_totals)

    expected = (10 * 0.85 + 30 * 0.78) / 40
    assert n.links.at["JP0 residential rural gas boiler", "efficiency"] == (
        pytest.approx(expected)
    )
    # Thermal capacity and the cost per unit of thermal capacity are preserved.
    boilers = n.links.filter(like="gas boiler", axis=0)
    assert (boilers.capital_cost / boilers.efficiency).tolist() == pytest.approx(
        [100.0] * len(boilers)
    )
    assert (boilers.p_nom * boilers.efficiency).tolist() == pytest.approx(
        [10.0] * len(boilers)
    )
    # Uncalibrated sectors and other countries keep technology values.
    for link in (
        "JP0 services urban decentral gas boiler",
        "KR0 residential rural gas boiler",
    ):
        assert n.links.at[link, "efficiency"] == 0.97
        assert n.links.at[link, "capital_cost"] == pytest.approx(97.0)

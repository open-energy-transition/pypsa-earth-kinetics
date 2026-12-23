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
    # Uncalibrated sectors and other countries keep technology efficiencies.
    assert n.links.at["JP0 services urban decentral gas boiler", "efficiency"] == 0.97
    assert n.links.at["KR0 residential rural gas boiler", "efficiency"] == 0.97

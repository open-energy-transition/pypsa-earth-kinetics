# SPDX-FileCopyrightText: PyPSA-Earth and PyPSA-Eur Authors
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Check Japan heat end-use shares against doc/japan_heat_calibration.md."""

from pathlib import Path

import pandas as pd
import pytest

SHARES = (
    Path(__file__).resolve().parents[1] / "data" / "demand" / "heat_end_use_shares.csv"
)
FUELS = {"electricity", "gas", "oil", "biomass"}


@pytest.fixture(scope="module")
def shares():
    df = pd.read_csv(SHARES)
    return df[df.country.eq("JP")].set_index(["sector", "fuel"])


def harmonic(fraction, cop, resistive):
    return 1 / (fraction / cop + (1 - fraction) / resistive)


def residential_shares():
    total = 7280
    fuel = {"elec": 0.530, "gas": 0.201, "lpg": 0.105, "kero": 0.160}
    space = {"elec": 635, "gas": 244, "lpg": 73, "kero": 882}
    water = {"elec": 231, "gas": 964, "lpg": 453, "kero": 283}
    oil = total * (fuel["lpg"] + fuel["kero"])
    return {
        "electricity": (
            space["elec"] / (total * fuel["elec"]),
            water["elec"] / (total * fuel["elec"]),
        ),
        "gas": (
            space["gas"] / (total * fuel["gas"]),
            water["gas"] / (total * fuel["gas"]),
        ),
        "oil": (
            (space["lpg"] + space["kero"]) / oil,
            (water["lpg"] + water["kero"]) / oil,
        ),
        "biomass": (0.75 * 0.4136, 0.75 * (1 - 0.4136)),
    }


def services_shares():
    unsd = {"electricity": 288.2835, "gas": 98.5998, "oil": 89.7059, "heat": 0.7668}
    lpg = 10.3773
    scale = sum(unsd.values()) * 0.137 / 27.5
    gas_fraction = unsd["gas"] / (unsd["gas"] + lpg)
    return {
        "electricity": (
            4.7 * scale / unsd["electricity"],
            2.0 * scale / unsd["electricity"],
        ),
        "gas": (
            7.1 * gas_fraction * scale / unsd["gas"],
            11.2 * gas_fraction * scale / unsd["gas"],
        ),
        "oil": (
            (12.8 + 7.1 * (1 - gas_fraction)) * scale / unsd["oil"],
            (7.6 + 11.2 * (1 - gas_fraction)) * scale / unsd["oil"],
        ),
        "biomass": (0.0, 0.0),
    }


def test_complete_and_valid(shares):
    for sector in ("residential", "services"):
        assert set(shares.loc[sector].index) == FUELS
    assert shares[["space_share", "water_share"]].ge(0).all().all()
    assert (shares.space_share + shares.water_share).le(1).all()
    assert shares[["space_efficiency", "water_efficiency"]].gt(0).all().all()


@pytest.mark.parametrize(
    "sector,expected",
    [("residential", residential_shares()), ("services", services_shares())],
)
def test_end_use_shares(shares, sector, expected):
    for fuel, (space, water) in expected.items():
        row = shares.loc[(sector, fuel)]
        assert row.space_share == pytest.approx(space, abs=1e-6)
        assert row.water_share == pytest.approx(water, abs=1e-6)


def test_electric_heating_efficiency(shares):
    hp_space = 39.4 / (39.4 + 7.2 + 16.4 + 0.7 + 0.8)
    hp_water = 16.8 / (16.8 + 7.6)
    space = harmonic(hp_space, cop=2.8, resistive=1.0)
    water = harmonic(hp_water, cop=2.5, resistive=0.76)

    for sector in ("residential", "services"):
        row = shares.loc[(sector, "electricity")]
        assert row.space_efficiency == pytest.approx(space, abs=1e-6)
        assert row.water_efficiency == pytest.approx(water, abs=1e-6)


def test_fuel_efficiencies(shares):
    oil_water = (453 * 0.782 / 0.914 + 283 * 0.813 / 0.937) / (453 + 283)
    expected = {
        ("residential", "gas"): (0.85, 0.78),
        ("residential", "oil"): (0.95, oil_water),
        ("residential", "biomass"): (0.82, 0.82),
        ("services", "gas"): (0.85, 0.78),
        ("services", "oil"): (0.86, 0.86),
        ("services", "biomass"): (0.82, 0.82),
    }
    for key, (space, water) in expected.items():
        assert shares.loc[key, "space_efficiency"] == pytest.approx(space, abs=1e-6)
        assert shares.loc[key, "water_efficiency"] == pytest.approx(water, abs=1e-6)

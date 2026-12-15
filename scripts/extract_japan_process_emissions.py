# SPDX-FileCopyrightText: PyPSA-Earth Authors
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Extract Japanese process emissions from the NIES 2025 inventory."""

import argparse
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pandas as pd
from _helpers import content_retrieve
from lxml import html


def retrieve_inventory(archive_url, filename, output):
    """Retrieve the selected workbook via the official GIO archive page."""
    archive = html.parse(content_retrieve(archive_url))
    links = {
        urljoin(archive_url, href)
        for href in archive.xpath("//a/@href")
        if Path(urlsplit(href).path).name == filename
    }
    if len(links) != 1:
        raise ValueError(
            f"Expected one GIO archive entry for {filename}, found {len(links)}."
        )

    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_bytes(content_retrieve(links.pop()).getvalue())


def extract_inventory(workbook):
    df = pd.read_excel(workbook, sheet_name="2.CO2-sector", header=None)

    mapping = {
        "2.A": (23, "Mineral Industry"),
        "2.B": (23, "Chemical Industry"),
        "2.B.1": (24, "Ammonia Production"),
        "2.C": (23, "Metal Industry"),
        "2.D": (23, "Non-energy Products from Fuels and Solvent Use"),
    }

    records = []

    for code, (col, label) in mapping.items():
        rows = df.loc[df[col].astype(str).str.strip().eq(label)]

        if len(rows) != 1:
            raise ValueError(f"Unexpected inventory structure: {label}")

        for year in [2018, 2023]:
            columns = df.columns[df.loc[3].eq(year)]

            if len(columns) != 1:
                raise ValueError(f"Missing inventory year: {year}")

            records.append(
                {
                    "country_iso3": "JPN",
                    "reference_year": year,
                    "ipcc_code": code,
                    "emissions_tco2": float(rows[columns[0]].iloc[0]) * 1000,
                    "source": "Created based on The GHG Emissions Data of Japan (1990-2023), GIO, NIES, 2025",
                }
            )

    result = pd.DataFrame(records)
    metal = result.loc[result.ipcc_code.eq("2.C")].copy()

    # Metal CO2 allocation based on the NID 2025, Table 4-41.
    result = pd.concat(
        [
            result,
            metal.assign(ipcc_code="2.C.1"),
            metal.assign(ipcc_code="2.C.3", emissions_tco2=0.0),
        ],
        ignore_index=True,
    )

    return result.sort_values(["country_iso3", "reference_year", "ipcc_code"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    extract_inventory(args.workbook).to_csv(args.output, index=False)

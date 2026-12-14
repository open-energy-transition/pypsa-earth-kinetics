# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Retrieve the source files of an optional custom dataset.

The files are listed in ``data/custom_datasets/{dataset}/{country}/sources.csv``:
every row with a ``retrieve_as`` file name is downloaded from its ``url``.
Source files are kept locally and not committed, so that datasets built from
sources that may not be redistributed can still be reproduced.
"""

from pathlib import Path

import pandas as pd
import requests
from _helpers import configure_logging, create_logger

logger = create_logger(__name__)


def retrieve_sources(sources_csv, raw_dir, timeout=120):
    """
    Download every source in ``sources_csv`` that has a ``retrieve_as`` name.

    Raises if one file name is listed with different URLs.
    """
    sources = pd.read_csv(sources_csv, dtype=str)
    files = sources.dropna(subset=["retrieve_as"])[["retrieve_as", "url"]]
    files = files.drop_duplicates()
    conflicts = files[files.retrieve_as.duplicated()]
    if not conflicts.empty:
        raise ValueError(
            f"Files listed with several URLs in {sources_csv}: "
            f"{sorted(conflicts.retrieve_as)}"
        )

    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name, url in files.itertuples(index=False):
        logger.info(f"Downloading {name} from {url}")
        response = requests.get(
            url, timeout=timeout, headers={"User-Agent": "pypsa-earth"}
        )
        response.raise_for_status()
        (raw_dir / name).write_bytes(response.content)


if __name__ == "__main__":
    if "snakemake" not in globals():
        from _helpers import mock_snakemake

        snakemake = mock_snakemake(
            "retrieve_custom_dataset", dataset="heating_stock", country="JP"
        )
    configure_logging(snakemake)

    retrieve_sources(snakemake.input.sources, snakemake.output.raw)

# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Build an optional custom dataset from its retrieved source files.

Calls ``build(raw_dir, data_dir, output_dir)`` of the module
``scripts/custom_datasets/{dataset}_{country}.py``. ``data_dir`` holds the
committed inputs (source register, assumptions); the output is written to
``resources`` and is not committed.
"""

import importlib
import sys
from pathlib import Path

from _helpers import configure_logging, create_logger

logger = create_logger(__name__)

sys.path.insert(0, str(Path(__file__).parent))


def build_dataset(dataset, country, raw_dir, data_dir, output_dir):
    module_name = f"custom_datasets.{dataset}_{country.lower()}"
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        raise NotImplementedError(
            f"No processor for dataset {dataset!r} and country {country!r} "
            f"(expected scripts/custom_datasets/{dataset}_{country.lower()}.py)"
        ) from error
    logger.info(f"Building {dataset} for {country} with {module_name}")
    module.build(Path(raw_dir), Path(data_dir), Path(output_dir))


if __name__ == "__main__":
    if "snakemake" not in globals():
        from _helpers import mock_snakemake

        snakemake = mock_snakemake(
            "build_custom_dataset", dataset="heating_stock", country="JP"
        )
    configure_logging(snakemake)

    build_dataset(
        snakemake.wildcards.dataset,
        snakemake.wildcards.country,
        snakemake.input.raw,
        Path(snakemake.input.sources).parent,
        snakemake.output[0],
    )

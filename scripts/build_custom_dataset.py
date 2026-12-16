# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Build an optional custom dataset from its source files.

Verifies each source file against the checksum registered in
``configs/datasources_url_map.yaml``, including files provided manually, then
calls ``build(files, data_dir, output_dir)`` of the module
``scripts/custom_datasets/{dataset}_{country}.py``. ``data_dir`` holds the
source register and assumptions; the output is written to ``resources``.
"""

import importlib
import sys
from pathlib import Path

from _helpers import configure_logging, create_logger

sys.path.insert(0, str(Path(__file__).parent))

from custom_datasets import registered_sources  # noqa: E402
from data_inventory import verify_checksum  # noqa: E402

logger = create_logger(__name__)


def verified_source_files(dataset, country):
    """Local source files keyed by (inventory entry, version), checksums verified."""
    files = {}
    for key, meta in registered_sources(dataset, country).items():
        path = Path(meta["output"])
        if meta.get("checksum"):
            try:
                verify_checksum(path, meta["checksum"])
            except ValueError as error:
                raise ValueError(
                    f"{error}. The file differs from version {meta.get('version')} "
                    f"of {meta['name']} in configs/datasources_url_map.yaml: "
                    "delete it to download the registered version, or register "
                    "the new version."
                ) from None
        files[key] = path
    return files


def build_dataset(dataset, country, data_dir, output_dir):
    """Build a dataset and country with its processor module."""
    module_name = f"custom_datasets.{dataset}_{country.lower()}"
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        raise NotImplementedError(
            f"No processor for dataset {dataset!r} and country {country!r} "
            f"(expected scripts/custom_datasets/{dataset}_{country.lower()}.py)"
        ) from error
    files = verified_source_files(dataset, country)
    logger.info(f"Building {dataset} for {country} with {module_name}")
    module.build(files, Path(data_dir), Path(output_dir))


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
        Path(snakemake.input.sources).parent,
        snakemake.output[0],
    )

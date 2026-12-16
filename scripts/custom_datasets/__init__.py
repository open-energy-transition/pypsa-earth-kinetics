# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Processors for optional custom datasets (``custom_datasets_retrieval``).

Each dataset and country has a module ``<dataset>_<country>.py`` with a
function ``build(files, data_dir, output_dir)``, where ``files`` maps
(data inventory entry, version) to the local source file.

Source files are registered in ``configs/datasources_url_map.yaml`` and
referenced in the columns ``datasource`` and ``version`` of
``data/custom_datasets/<dataset>/<country>/sources.csv``.
"""

from pathlib import Path

import pandas as pd
from data_inventory import get_datasource_metadata

DATA_DIR = Path("data/custom_datasets")
PROCESSOR_DIR = Path("scripts/custom_datasets")


def source_register(dataset, country):
    """Path of the source register of a dataset and country."""
    return DATA_DIR / dataset / country / "sources.csv"


def registered_sources(dataset, country):
    """
    Data inventory metadata of the source files referenced in the source
    register, keyed by (inventory entry, version).
    """
    register = pd.read_csv(source_register(dataset, country), dtype=str)
    refs = register.dropna(subset=["datasource"])[["datasource", "version"]]
    sources = {}
    for name, version in refs.drop_duplicates().itertuples(index=False):
        version = None if pd.isna(version) else version
        sources[(name, version)] = get_datasource_metadata(name, version)
    return sources


def source_files(dataset, country):
    """Local paths of the source files of a dataset and country."""
    return [meta["output"] for meta in registered_sources(dataset, country).values()]


def source_for_file(dataset, country, path):
    """Data inventory metadata of the source file stored at ``path``."""
    for meta in registered_sources(dataset, country).values():
        if Path(meta["output"]) == Path(path):
            return meta
    raise KeyError(
        f"{path} is not the output of any source in "
        f"{source_register(dataset, country)}"
    )


def processor_modules(dataset, country):
    """Modules used to build a dataset and country, as Snakemake inputs."""
    modules = [
        PROCESSOR_DIR / "__init__.py",
        PROCESSOR_DIR / f"{dataset}.py",
        PROCESSOR_DIR / f"{dataset}_{country.lower()}.py",
    ]
    return [str(module) for module in modules if module.exists()]

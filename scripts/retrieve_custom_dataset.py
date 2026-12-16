# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Retrieve one source file of an optional custom dataset.

The file is registered in ``configs/datasources_url_map.yaml``: it is
downloaded from the ``url`` of the selected version and verified against its
``checksum``. Sources marked ``retrieval: manual`` are not downloaded; they
must be saved at their ``output`` path, which is also how any registered
source can be provided without downloading it.
"""

from pathlib import Path

from _helpers import configure_logging, create_logger
from retrieve_databundle_light import download_and_unpack

logger = create_logger(__name__)


def retrieve_source(source, output, disable_progress=False):
    """Download a registered source file to ``output``."""
    label = f"{source['name']} (version {source.get('version')})"
    instructions = (
        f"Download it from {source.get('url') or source.get('origin_url')} "
        f"and save it as {output}."
    )
    if source.get("retrieval") == "manual":
        raise FileNotFoundError(f"{label} must be provided manually. {instructions}")

    downloaded = download_and_unpack(
        url=source["url"],
        file_path=str(output),
        resource=label,
        destination=str(Path(output).parent),
        hot_run=True,
        unzip=False,
        disable_progress=disable_progress,
        checksum=source.get("checksum") or None,
    )
    if not downloaded:
        raise RuntimeError(f"Failed to retrieve {label}. {instructions}")


if __name__ == "__main__":
    if "snakemake" not in globals():
        from _helpers import mock_snakemake

        snakemake = mock_snakemake(
            "retrieve_custom_dataset",
            dataset="heating_stock",
            country="JP",
            filename="hptcj_databook_2025.pdf",
        )
    configure_logging(snakemake)

    retrieve_source(
        snakemake.params.source,
        snakemake.output[0],
        disable_progress=not snakemake.config["enable"].get("progress_bar", True),
    )

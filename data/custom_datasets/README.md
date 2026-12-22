<!--
SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors

SPDX-License-Identifier: CC-BY-4.0
-->

# Custom datasets

Optional datasets built locally from source files that cannot be
redistributed.

The repository contains, for each dataset and country:

- `configs/datasources_url_map.yaml`: one entry per source file, with URL,
  version, licence, checksum and local path (`output`).
- `{dataset}/{country}/sources.csv`: source register; files to retrieve are
  referenced in the columns `datasource` and `version`.
- `{dataset}/{country}/assumptions.csv`: parameters used by the processor.
- `scripts/custom_datasets/{dataset}_{country}.py`: processor, with a function
  `build(files, data_dir, output_dir)`.

Generated locally and git-ignored:

- `{dataset}/{country}/raw/`: source files.
- `resources/custom_datasets/{dataset}/{country}/`: derived dataset.

## Usage

In the configuration:

```yaml
custom_datasets_retrieval:
  enable: true
  datasets:
    heating_stock: ["JP"]
```

Then run:

```bash
snakemake -j1 build_custom_datasets
```

Each source file is downloaded and verified against its checksum. To
provide a file manually, save it at its `output` path; it is used if the
checksum matches. Sources that cannot be downloaded automatically are marked
`retrieval: manual` in their inventory version, and the workflow stops with
instructions until the file is provided.

## Adding a dataset or country

1. Register each source file in `configs/datasources_url_map.yaml`, with
   `default_version` and `versions` (`output`, `url`, `checksum`); store files
   under `data/custom_datasets/{dataset}/{country}/raw/`.
2. Create `{dataset}/{country}/sources.csv` with the columns of an existing
   register; reference the files in `datasource` and `version`.
3. Add `scripts/custom_datasets/{dataset}_{country}.py` with `build()`.
4. Add the dataset to `custom_datasets_retrieval` in `config.default.yaml`.

## Datasets

| Dataset | Countries | Description |
|---|---|---|
| `heating_stock` | JP | Historical heating equipment stock; see `doc/japan_heating_stock.md` |

<!--
SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors

SPDX-License-Identifier: CC-BY-4.0
-->

# Custom datasets

Optional datasets built locally from source files that cannot be
redistributed.

The repository contains, for each dataset and country:

- `{dataset}/{country}/sources.csv`: source register; files to download in
  column `retrieve_as`.
- `{dataset}/{country}/assumptions.csv`: parameters used by the processor.
- `scripts/custom_datasets/{dataset}_{country}.py`: processor, with a function
  `build(raw_dir, data_dir, output_dir)`.

Generated locally and git-ignored:

- `{dataset}/{country}/raw/`: downloaded source files.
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

## Adding a dataset or country

1. Create `{dataset}/{country}/sources.csv` with the columns of an existing
   register; set `retrieve_as` for each file to download.
2. Add `scripts/custom_datasets/{dataset}_{country}.py` with `build()`.
3. Add the dataset to `custom_datasets_retrieval` in `config.default.yaml`.

## Datasets

| Dataset | Countries | Description |
|---|---|---|
| `heating_stock` | JP | Historical heating equipment stock; see `doc/japan_heating_stock.md` |

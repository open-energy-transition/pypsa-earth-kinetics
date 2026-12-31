<!--
SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors

SPDX-License-Identifier: CC-BY-4.0
-->

# KINETICS release notes

This changelog documents KINETICS-specific changes. Upstream PyPSA-Earth changes are documented separately in the [PyPSA-Earth release notes](release-notes.md).

## Upcoming release

**New Features and Major Changes**

* Automate retrieval and extraction of the versioned Japanese national GHG inventory from the GIO archive [PR #58](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/58).

* Introduce and validate Japan-specific residential fuel and heating end-use shares [PR #58](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/58).

* Revise Japan heating conversion efficiencies and services heating end-use shares using sourced seasonal efficiencies and revised UNSD statistics, apply the reconstruction efficiencies to decentral boilers under historical heating fuel constraints while preserving thermal capacities and output-based capacity costs, and document Japan heating and cooling reference data [PR #84](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/84).

* Calibrate industrial process emissions for Japan using the NIES 2025 national inventory (FY2023 data), with industry-specific projections for future planning horizons. [PR #58](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/58)

* Include unspecified industrial subsectors in the Japan energy demand calibration. [PR #85](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/85)

* Disable CCS infrastructure and capture-enabled hydrogen production in the Japan FY2023 historical scenario to reflect the absence of installed CCS capacity. [PR #85](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/85)

**Minor Changes and bug-fixing**

* Japan scenarios now use the cutout name `cutout-2023-era5.nc` derived from the configured snapshots. An existing `cutout-2013-era5.nc` can be renamed if it already contains the required 2023 weather data and spatial coverage. [PR #90](https://github.com/open-energy-transition/pypsa-earth-kinetics/pull/90)

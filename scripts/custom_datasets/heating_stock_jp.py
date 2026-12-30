# SPDX-FileCopyrightText:  PyPSA-Earth and PyPSA-Eur Authors
#
# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Historical heating technology stock of Japan, FY2023.

Builds the stock table defined in ``heating_stock.STOCK_COLUMNS`` from the
source files registered in ``configs/datasources_url_map.yaml`` and referenced
in ``data/custom_datasets/heating_stock/JP/sources.csv``:

1. Units in use: from the MOE household CO2 survey where available, otherwise
   reconstructed from HPTCJ annual shipments with a survival curve.
2. Rated thermal output and input capacity per technology.
3. Model carriers: kerosene and LPG -> oil; gas appliances split into city gas
   and LPG by the residential energy shares.
4. Regional and city-class rows for technologies covered by the survey.
5. Residential final energy and useful heat by end use and fuel.
6. Share of the stock still in use in later years (survival).

Requires ``pdftotext`` (poppler) on the PATH to read the HPTCJ tables.
"""

import logging
import re
import shutil
import subprocess

import numpy as np
import pandas as pd

from .heating_stock import (
    COMPARABLE,
    HEATING,
    INCLUDES_INDUSTRY,
    NO_MODEL_EQUIVALENT,
    PEAK_RATING,
    PERSONAL_HEATING,
    REVERSIBLE,
    SHIPMENTS,
    STOCK_COLUMNS,
    SURVEY,
    SURVIVAL_COLUMNS,
    missing_row,
    stock_from_shipments,
    surviving_share,
)

logger = logging.getLogger(__name__)

REFERENCE_YEAR = 2023
# Years of the survival table (share of the REFERENCE_YEAR stock in use).
SURVIVAL_YEARS = range(REFERENCE_YEAR, 2051)
KWH_PER_MCAL = 1.163
BOUNDS = ("value_num", "low_num", "high_num")

# --- HPTCJ Data Book -------------------------------------------------------

# Data inventory entry; its versions are the Data Book editions used.
HPTCJ_DATASOURCE = "hptcj_databook"
HPTCJ_EDITIONS = ("2024", "2025")

# Shipment tables: PDF page -> (section, sector, multiplier to units)
HPTCJ_SHIPMENT_PAGES = {
    14: ("9", "residential", 1000),  # room AC, thousand units
    15: ("10", "residential", 1),  # heating appliances
    16: ("11", "residential", 1),  # water heaters
    17: ("12", "services_industry", 1),  # refrigeration and AC
    18: ("13", "services_industry", 1),  # commercial water heaters
}

# Residential energy per household by end use and fuel (section 7). The
# 2024 edition reports FY2023.
HPTCJ_END_USE = {"edition": "2024", "page": 12, "section": "7"}
HPTCJ_END_USE_FUELS = [
    "electricity",
    "solar",
    "coal etc.",
    "city gas",
    "LPG",
    "kerosene",
]
HPTCJ_END_USES = {"暖房": "space", "給湯": "water"}

# HPTCJ row labels -> English technology names
HPTCJ_TECHNOLOGIES = {
    "ルームエアコン": "room air conditioner",
    "エアコン": "room air conditioner",
    "ガス温水給湯暖房機": "gas hot-water heating unit",
    "石油ストーブ": "kerosene stove",
    "石油温風暖房機": "kerosene fan heater",
    "電気温水器": "electric water heater",
    "ガス湯沸器": "gas water heater",
    "ガス風呂がま": "gas bath boiler",
    "石油給湯器": "kerosene water heater",
    "太陽熱温水器": "solar water heater",
    "家庭用ヒートポンプ給湯機": "heat pump water heater (EcoCute)",
    "パッケージエアコン": "packaged air conditioner",
    "氷蓄熱パッケージエアコン": "ice-storage packaged air conditioner",
    "チリングユニット": "chilling unit",
    "ガスエンジンヒートポンプエアコン": "gas engine heat pump air conditioner",
    "吸収式冷凍機": "absorption chiller",
    "ターボ冷凍機": "turbo chiller",
    "業務用ヒートポンプ給湯機": "commercial heat pump water heater",
}
# Labels printed over two lines; the number row follows the first part.
HPTCJ_LABEL_ALIASES = {"ガスエンジン": "ガスエンジンヒートポンプエアコン"}

_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+|[-ー])"

# --- MOE household CO2 survey ----------------------------------------------

# Tables: table -> data inventory entry, at survey version MOE_VERSION.
MOE_VERSION = "FY2023"
MOE_TABLES = {
    "2-1": "moe_household_co2_table_2_1",  # appliances in use per household
    "2-3": "moe_household_co2_table_2_3",  # year of manufacture (TV, fridge, AC)
    "2-5": "moe_household_co2_table_2_5",  # water heater type
    "3-1": "moe_household_co2_table_3_1",  # heating appliances in use
}
# Tabulation numbers (集計No.) used: national, regions, city classes.
MOE_LEVELS = {"1": "national", "2": "region", "5": "city_class"}
MOE_AREAS = {
    "全国": "JP",
    "北海道": "JP Hokkaido",
    "東北": "JP Tohoku",
    "関東甲信": "JP Kanto-Koshin",
    "北陸": "JP Hokuriku",
    "東海": "JP Tokai",
    "近畿": "JP Kinki",
    "中国": "JP Chugoku",
    "四国": "JP Shikoku",
    "九州": "JP Kyushu",
    "沖縄": "JP Okinawa",
    "都市階級1": "JP city class 1",
    "都市階級2": "JP city class 2",
    "都市階級3": "JP city class 3",
}
MOE_WEIGHT_COLUMN = 4  # households per 100,000 (抽出率調整)
MOE_LABEL_COLUMNS = {"national": 1, "region": 2, "city_class": 2}

# Units in use from the MOE survey: technology -> (table, item, category, kind).
# kind "avg": units per household; "share": % of households (one unit each).
# Technologies sharing an item are split by their reconstructed stock.
SURVEY_STOCK = {
    "heat pump water heater (EcoCute)": (
        "2-5",
        "給湯器・給湯システムの種類",
        "電気ヒートポンプ式給湯器（エコキュート、ネオキュート）",
        "share",
    ),
    "electric water heater": (
        "2-5",
        "給湯器・給湯システムの種類",
        "電気温水器",
        "share",
    ),
    "kerosene water heater": (
        "2-5",
        "給湯器・給湯システムの種類",
        "灯油給湯器（エコフィールを含む）、灯油風呂がま",
        "share",
    ),
    "kerosene stove": (
        "3-1",
        "個別暖房機器の使用台数＜灯油＞灯油ストーブ類を使用",
        "",
        "avg",
    ),
    "kerosene fan heater": (
        "3-1",
        "個別暖房機器の使用台数＜灯油＞灯油ストーブ類を使用",
        "",
        "avg",
    ),
    "electric stove": (
        "3-1",
        "個別暖房機器の使用台数＜電気＞電気ストーブ類を使用",
        "",
        "avg",
    ),
    "electric carpet or kotatsu": (
        "3-1",
        "個別暖房機器の使用台数＜電気＞電気カーペット・こたつを使用",
        "",
        "avg",
    ),
    "electric storage heater": (
        "3-1",
        "個別暖房機器の使用台数＜電気＞電気蓄熱暖房器を使用",
        "",
        "avg",
    ),
    "gas stove": (
        "3-1",
        "個別暖房機器の使用台数＜ガス＞ガスストーブ類を使用",
        "",
        "avg",
    ),
    "wood stove": (
        "3-1",
        "個別暖房機器の使用台数＜木質系＞木質系燃料を使用するストーブ類を使用",
        "1台",
        "share",
    ),
}
# Survey items used only to distribute a national stock over areas.
SURVEY_DISTRIBUTION = {
    "room air conditioner": ("2-1", "エアコン", "", "avg"),
}
# Heating sized for one person rather than a room.
PERSONAL = {"electric carpet or kotatsu"}
# Instantaneous water heaters are rated for peak tap flow, not for average
# heat demand.
INSTANTANEOUS = {"gas water heater", "gas bath boiler", "kerosene water heater"}

# --- Technology mapping ----------------------------------------------------

# Source technology -> (sector, end_use, model_carrier, model_technology).
# model_technology None: no model equivalent. HPTCJ sections 12-13 combine
# services and industry ("services_industry"). Cooling-only equipment and
# solar water heaters (#74) are not part of the stock.
TECHNOLOGY_MAP = {
    # Reversible air-to-air units: counted once, as space heating heat pumps.
    "room air conditioner": ("residential", "space", "electricity", "air heat pump"),
    "packaged air conditioner": (
        "services_industry",
        "space",
        "electricity",
        "air heat pump",
    ),
    # Air-to-water heat pumps for water heating.
    "heat pump water heater (EcoCute)": (
        "residential",
        "water",
        "electricity",
        "air heat pump",
    ),
    "commercial heat pump water heater": (
        "services_industry",
        "water",
        "electricity",
        "air heat pump",
    ),
    "electric water heater": (
        "residential",
        "water",
        "electricity",
        "resistive heater",
    ),
    # METI gas appliance statistics include city gas and LPG appliances;
    # LPG maps to oil in the model, so these are split by fuel.
    "gas hot-water heating unit": ("residential", "space", "gas", "gas boiler"),
    "gas water heater": ("residential", "water", "gas", "gas boiler"),
    "gas bath boiler": ("residential", "water", "gas", "gas boiler"),
    "kerosene stove": ("residential", "space", "oil", "oil boiler"),
    "kerosene fan heater": ("residential", "space", "oil", "oil boiler"),
    "kerosene water heater": ("residential", "water", "oil", "oil boiler"),
    # Residential space heaters with survey data only (MOE table 3-1).
    "electric stove": ("residential", "space", "electricity", "resistive heater"),
    "electric carpet or kotatsu": (
        "residential",
        "space",
        "electricity",
        "resistive heater",
    ),
    "electric storage heater": (
        "residential",
        "space",
        "electricity",
        "resistive heater",
    ),
    "gas stove": ("residential", "space", "gas", "gas boiler"),
    "wood stove": ("residential", "space", "biomass", "biomass boiler"),
    # Gas-driven heat pumps: no model equivalent.
    "gas engine heat pump air conditioner": (
        "services_industry",
        "space",
        "gas",
        None,
    ),
}

# Air conditioners heat and cool with the same unit.
REVERSIBLE_TECHNOLOGIES = {
    "room air conditioner",
    "packaged air conditioner",
    "gas engine heat pump air conditioner",
}

# Technologies without source data: (sector, end_use, technology, model
# technology). Reported with empty capacities, not zero.
MISSING_TECHNOLOGIES = [
    ("services", "space and water", "gas boiler", "gas boiler"),
    ("services", "space and water", "oil boiler", "oil boiler"),
    ("services", "space and water", "electric boiler", "resistive heater"),
    ("services", "space", "biomass boiler", "biomass boiler"),
    ("residential", "space", "ground-source heat pump", "ground heat pump"),
    ("services", "space", "ground-source heat pump", "ground heat pump"),
    ("residential", "space", "heat pump hot-water floor heating", "air heat pump"),
]

# --- Source loaders --------------------------------------------------------


def _pdf_page_text(pdf, page):
    """Text of one PDF page with its layout kept (columns stay aligned)."""
    if shutil.which("pdftotext") is None:
        raise RuntimeError(
            "pdftotext not found. Install poppler (e.g. `conda install "
            "-c conda-forge poppler` or `apt install poppler-utils`)."
        )
    return subprocess.run(
        [
            *("pdftotext", "-layout", "-enc", "UTF-8"),
            *("-f", str(page), "-l", str(page), str(pdf), "-"),
        ],
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout


def _source_file(files, datasource, version):
    """Path of a source file, from the files passed to ``build``."""
    try:
        return files[(datasource, version)]
    except KeyError:
        raise KeyError(
            f"Source {datasource!r} version {version!r} is not referenced in "
            "sources.csv (columns datasource and version)."
        ) from None


def _parse_hptcj_table(text):
    """
    Parse one HPTCJ shipment page into (label, unit, fiscal_year, value) tuples.

    Tables are blocks of a ``年度`` (fiscal year) header followed by one row per
    technology. Missing values (``-``, ``ー``) are skipped. Chiller rows labelled
    ``（USRT）`` give capacity of the technology in the row above.
    """
    records, years, pending, last = [], None, "", None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("■"):  # ■ marks the source note
            continue
        if line.startswith("年度"):
            years = [int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", line)]
            continue
        if years is None:
            continue
        match = re.match(rf"^(.*?)((?:\s+{_NUMBER})+)\s*$", " " + line)
        values = re.findall(_NUMBER, match.group(2)) if match else []
        if match and len(values) == len(years):
            label = (match.group(1).strip() or pending).replace(" ", "")
            label = HPTCJ_LABEL_ALIASES.get(label, label)
            unit = "units"
            if label == "（USRT）":
                label, unit = last, "USRT"
            if label not in HPTCJ_TECHNOLOGIES:
                raise ValueError(f"Unknown HPTCJ label {label!r} in line {line!r}")
            records += [
                (label, unit, year, int(value.replace(",", "")))
                for year, value in zip(years, values)
                if value not in ("-", "ー")
            ]
            last, pending = label, ""
        elif not re.search(r"\d", line):
            pending += line  # label text without numbers, e.g. first half of a label
    return records


def load_hptcj_shipments(files):
    """
    Annual domestic shipments from the HPTCJ Data Book, sections 9-13.

    Combines all editions in ``HPTCJ_EDITIONS``; where editions overlap the
    newest is kept and revisions are logged. Section 9 (room air
    conditioners, thousand units) duplicates the exact counts in section 10
    and only contributes years section 10 lacks.
    """
    rows = []
    for edition in HPTCJ_EDITIONS:
        pdf = _source_file(files, HPTCJ_DATASOURCE, edition)
        for page, (section, sector, scale) in HPTCJ_SHIPMENT_PAGES.items():
            for label, unit, year, value in _parse_hptcj_table(
                _pdf_page_text(pdf, page)
            ):
                rows.append(
                    dict(
                        edition=edition,
                        section=section,
                        pdf_page=page,
                        sector=sector,
                        technology=HPTCJ_TECHNOLOGIES[label],
                        technology_jp=label,
                        unit=unit,
                        fiscal_year=year,
                        value=value * scale if unit == "units" else value,
                    )
                )
    df = pd.DataFrame(rows)

    room_ac = df.query("section == '10' and technology == 'room air conditioner'")
    s9_extra = df.query("section == '9'").pipe(
        lambda d: d[~d.fiscal_year.isin(room_ac.fiscal_year)]
    )
    df = pd.concat([df.query("section != '9'"), s9_extra])

    key = ["technology", "unit", "fiscal_year"]
    by_edition = df.pivot_table(
        index=key, columns="edition", values="value", aggfunc="first"
    )
    revised = by_edition.dropna()
    revised = revised[revised.nunique(axis=1) > 1]
    if not revised.empty:
        logger.info(f"HPTCJ values revised between editions (newest kept):\n{revised}")

    df = df.sort_values("edition").drop_duplicates(key, keep="last")
    df["source_id"] = "hptcj_db" + df.edition + "_s" + df.section.str.zfill(2)
    columns = [
        "source_id",
        "edition",
        "section",
        "pdf_page",
        "sector",
        "technology",
        "technology_jp",
        "unit",
        "fiscal_year",
        "value",
    ]
    return df.sort_values(["sector", "technology", "unit", "fiscal_year"])[columns]


def load_hptcj_end_use(files):
    """
    Residential energy per household by end use and fuel (HPTCJ section 7).

    Returns
    -------
    pd.DataFrame
        end_use, fuel, mcal_per_household (千kcal/世帯), source_id.
    """
    pdf = _source_file(files, HPTCJ_DATASOURCE, HPTCJ_END_USE["edition"])
    rows = []
    for line in _pdf_page_text(pdf, HPTCJ_END_USE["page"]).splitlines():
        # Chart labels may precede the row label on the same line.
        match = re.search(r"(暖房|給湯)\s*\[千kcal/((?:\s+[\d,]+)+)\s*$", line)
        if not match:
            continue
        values = [float(v.replace(",", "")) for v in match.group(2).split()]
        fuels, total = values[:-1], values[-1]
        if len(fuels) != len(HPTCJ_END_USE_FUELS) or abs(sum(fuels) - total) > 2:
            raise ValueError(f"Unexpected HPTCJ end-use row: {line!r}")
        rows += [
            dict(
                end_use=HPTCJ_END_USES[match.group(1)], fuel=fuel, mcal_per_household=v
            )
            for fuel, v in zip(HPTCJ_END_USE_FUELS, fuels)
        ]
    if len(rows) != 2 * len(HPTCJ_END_USE_FUELS):
        raise ValueError("HPTCJ end-use table not found")
    df = pd.DataFrame(rows)
    df["source_id"] = (
        f"hptcj_db{HPTCJ_END_USE['edition']}_s{HPTCJ_END_USE['section'].zfill(2)}"
    )
    return df


def load_moe_tables(files):
    """
    MOE household CO2 survey tables in ``MOE_TABLES``: national, regional and
    city-class rows.

    Returns
    -------
    pd.DataFrame
        Long format: table, level, area, weight (households per 100,000),
        item (header group), category, measure, value. Measures are e.g.
        ``平均[台/世帯]`` (units per household) and ``世帯数分布[%]`` (share
        of households, sampling-weighted).
    """
    rows = []
    for table, datasource in MOE_TABLES.items():
        path = _source_file(files, datasource, MOE_VERSION)
        sheet = pd.read_excel(path, header=None).fillna("")
        item = sheet.iloc[5].replace("", np.nan).ffill().fillna("")
        measure = sheet.iloc[7].replace("", np.nan).ffill().fillna("")
        for r in range(10, sheet.shape[0]):
            level = MOE_LEVELS.get(str(sheet.iat[r, 0]).strip())
            if level is None:
                continue
            label = str(sheet.iat[r, MOE_LABEL_COLUMNS[level]]).strip()
            if label not in MOE_AREAS:
                continue
            for column in range(MOE_WEIGHT_COLUMN + 1, sheet.shape[1]):
                value = sheet.iat[r, column]
                if value == "" or isinstance(value, str):
                    continue
                rows.append(
                    dict(
                        table=table,
                        level=level,
                        area=MOE_AREAS[label],
                        weight=float(sheet.iat[r, MOE_WEIGHT_COLUMN]),
                        item=str(item[column]).replace("\n", ""),
                        category=str(sheet.iat[9, column]).strip(),
                        measure=str(measure[column]).replace("\n", ""),
                        value=float(value),
                    )
                )
    return pd.DataFrame(rows)


def load_sources(files):
    """Load all source extracts, keyed by name."""
    return {
        "hptcj_shipments": load_hptcj_shipments(files),
        "hptcj_end_use": load_hptcj_end_use(files),
        "moe_survey": load_moe_tables(files),
    }


# --- Stock -----------------------------------------------------------------


def load_assumptions(path):
    """``assumptions.csv`` with numeric copies of value, low and high."""
    assumptions = pd.read_csv(path)
    for column in ("value", "low", "high"):  # text rows (e.g. methods) become NaN
        assumptions[column + "_num"] = pd.to_numeric(
            assumptions[column], errors="coerce"
        )
    return assumptions


def _assumption(assumptions, technology, parameter):
    row = assumptions.query("technology == @technology and parameter == @parameter")
    if row.empty:
        raise KeyError(f"No assumption {parameter!r} for {technology!r}")
    return row.iloc[0]


def annual_shipments(shipments, technology, first_year=1990, last_year=REFERENCE_YEAR):
    """
    Complete annual shipment series for one technology.

    Missing fiscal years are linearly interpolated. EcoCute starts at zero
    in FY2000 (launched 2001; HPTCJ reports it from FY2005).
    """
    series = (
        shipments.query("technology == @technology and unit == 'units'")
        .set_index("fiscal_year")["value"]
        .astype(float)
    )
    if technology == "heat pump water heater (EcoCute)":
        series[2000] = 0.0
    years = range(max(first_year, series.index.min()), last_year + 1)
    return series.reindex(years).interpolate(method="index")


def city_gas_shares(end_use):
    """
    Share of city gas in residential gas use (city gas + LPG) by end use.

    Applied to gas appliance counts, which include LPG appliances.
    """
    gas = end_use.pivot_table(
        index="end_use", columns="fuel", values="mcal_per_household"
    )
    return gas["city gas"] / (gas["city gas"] + gas["LPG"])


def survey_per_household(survey, spec, level="national"):
    """
    Units per household for each area of ``level`` from a survey item spec
    ``(table, item, category, kind)``, with each area's household weight.
    """
    table, item, category, kind = spec
    measure = "平均[台/世帯]" if kind == "avg" else "世帯数分布[%]"
    rows = survey.query(
        "table == @table and level == @level and item == @item "
        "and category == @category and measure == @measure"
    ).drop_duplicates("area")
    if rows.empty:
        raise KeyError(f"MOE survey value not found for {spec!r} at {level!r}")
    per_household = rows.set_index("area").value / (100 if kind == "share" else 1)
    return per_household, rows.set_index("area").weight


def build_stock(sources, assumptions):
    """
    Assemble the stock table in the schema of ``STOCK_COLUMNS``.

    National rows: units in use come from the MOE household survey where it
    covers a technology (``SURVEY_STOCK``); otherwise they are reconstructed
    from shipments with a Weibull survival curve (central, low and high
    mean lifetime). Units are multiplied by rated thermal output per unit;
    input capacity is thermal capacity divided by rated efficiency. Gas
    appliances are split into city gas (model gas) and LPG (model oil).
    Technologies without data get rows with empty capacities.

    Regional and city-class rows distribute the national rows of
    technologies with survey data by the survey's units in use per area.
    """
    shipments = sources["hptcj_shipments"]
    survey = sources["moe_survey"]
    end_use = sources["hptcj_end_use"]
    gas_shares = city_gas_shares(end_use)
    shape = _assumption(assumptions, "*", "weibull_shape").value_num
    households = _assumption(assumptions, "*", "households")
    section_ids = shipments.groupby("technology").source_id.agg(
        lambda ids: "; ".join(sorted(set(ids)))
    )

    def reconstructed_units(technology):
        series = annual_shipments(shipments, technology)
        life = _assumption(assumptions, technology, "mean_lifetime")
        units = {
            b: stock_from_shipments(series, life[b], REFERENCE_YEAR, shape)
            for b in BOUNDS
        }
        method = (
            f"Shipments FY{series.index.min()}-{REFERENCE_YEAR} (gaps interpolated), "
            f"Weibull survival (mean {life.value_num:g} y "
            f"[{life.low_num:g}-{life.high_num:g}], shape {shape:g})"
        )
        return units, method

    reconstructed = {
        t: reconstructed_units(t)
        for t in TECHNOLOGY_MAP
        if t in set(shipments.technology)
    }

    rows = []
    for technology, (sector, end_use_, carrier, model_tech) in TECHNOLOGY_MAP.items():
        rating = _assumption(assumptions, technology, "thermal_output_per_unit")
        efficiency = _assumption(assumptions, technology, "rated_efficiency")
        notes = []
        if technology in SURVEY_STOCK:
            spec = SURVEY_STOCK[technology]
            per_household = survey_per_household(survey, spec)[0].iloc[0]
            units = {b: per_household * households[b] * 1e6 for b in BOUNDS}
            # Split items covering several technologies by reconstructed stock.
            group = [t for t, v in SURVEY_STOCK.items() if v[:3] == spec[:3]]
            if len(group) > 1:
                total = sum(reconstructed[t][0]["value_num"] for t in group)
                share = reconstructed[technology][0]["value_num"] / total
                units = {b: u * share for b, u in units.items()}
                notes.append(f"{share:.2f} of MOE item, split by reconstructed stock")
            if technology in reconstructed:
                notes.append(
                    f"reconstructed from shipments: "
                    f"{reconstructed[technology][0]['value_num'] / 1e6:.1f} M units"
                )
            method = (
                f"MOE household CO2 survey FY2023, units in use (table {spec[0]}), "
                f"x households {households.value_num:g} M "
                f"[{households.low_num:g}-{households.high_num:g}]"
            )
            basis, source_id = SURVEY, f"moe_kateico2_fy2023_t{spec[0]}"
        else:
            units, method = reconstructed[technology]
            basis, source_id = SHIPMENTS, section_ids[technology]
        method += (
            f"; {rating.value_num:g} kW/unit [{rating.low_num:g}-{rating.high_num:g}]"
            f"; rated efficiency {efficiency.value_num:g} "
            f"[{efficiency.low_num:g}-{efficiency.high_num:g}]"
        )
        thermal = {b: units[b] * rating[b] / 1e3 for b in BOUNDS}
        # Low input: low thermal at high efficiency; high input the reverse.
        inputs = {
            "value_num": thermal["value_num"] / efficiency.value_num,
            "low_num": thermal["low_num"] / efficiency.high_num,
            "high_num": thermal["high_num"] / efficiency.low_num,
        }

        flags = []
        if technology in INSTANTANEOUS:
            flags.append(PEAK_RATING)
        if technology in PERSONAL:
            flags.append(PERSONAL_HEATING)
        if model_tech is None:
            flags.append(NO_MODEL_EQUIVALENT)
        if sector == "services_industry":
            flags.append(INCLUDES_INDUSTRY)
        base = dict(
            reference_year=REFERENCE_YEAR,
            geography="JP",
            geography_level="national",
            sector=sector,
            end_use=end_use_,
            technology=technology,
            data_basis=basis,
            source_id=f"{source_id}; assumptions.csv",
            estimation_method=method,
            coverage_flag="; ".join(flags) or COMPARABLE,
        )

        # Split gas appliances (excluding gas engine heat pumps) by fuel.
        if carrier == "gas" and model_tech is not None:
            share = gas_shares[end_use_]
            parts = [
                (share, "gas", model_tech, "city gas share"),
                (1 - share, "oil", "oil boiler", "LPG share"),
            ]
        else:
            parts = [(1.0, carrier, model_tech, None)]

        for factor, part_carrier, part_tech, label in parts:
            row = dict(
                base,
                model_carrier=part_carrier,
                model_technology=part_tech,
                operating_mode=(
                    REVERSIBLE if technology in REVERSIBLE_TECHNOLOGIES else HEATING
                ),
            )
            for name, values in (
                ("equipment_count", units),
                ("input_capacity", inputs),
                ("thermal_capacity", thermal),
            ):
                suffix = "_mw" if name != "equipment_count" else ""
                row[name + suffix] = values["value_num"] * factor
                row[name + "_low" + suffix] = values["low_num"] * factor
                row[name + "_high" + suffix] = values["high_num"] * factor
            split_note = (
                [
                    f"{label} {factor:.2f} of units (residential energy shares, "
                    f"{end_use.source_id.iloc[0]})"
                ]
                if label
                else []
            )
            row["notes"] = "; ".join(notes + split_note) or None
            rows.append(row)

    for sector, end_use_, technology, model_tech in MISSING_TECHNOLOGIES:
        rows.append(
            missing_row(REFERENCE_YEAR, "JP", sector, end_use_, technology, model_tech)
        )

    national = pd.DataFrame(rows, columns=STOCK_COLUMNS)
    stock = pd.concat([national, distribute(national, survey)], ignore_index=True)

    count_columns = [c for c in STOCK_COLUMNS if c.startswith("equipment_count")]
    stock[count_columns] = stock[count_columns].round(-3)
    capacity_columns = [c for c in STOCK_COLUMNS if c.endswith("_mw")]
    stock[capacity_columns] = stock[capacity_columns].round(0)
    return stock


def distribute(national, survey):
    """
    Regional and city-class rows for technologies with survey data.

    Each national row is split by the area's share of units in use: units
    per household in the area times the area's household weight. National
    fuel splits (city gas / LPG) and split shares between technologies
    sharing a survey item are applied unchanged.
    """
    specs = {**SURVEY_DISTRIBUTION, **SURVEY_STOCK}
    numeric = [
        c
        for c in STOCK_COLUMNS
        if c.startswith(("equipment_count", "input_", "thermal_"))
    ]
    rows = []
    for level in ("region", "city_class"):
        for technology, spec in specs.items():
            per_household, weight = survey_per_household(survey, spec, level)
            share = per_household * weight / (per_household * weight).sum()
            for _, row in national[national.technology == technology].iterrows():
                for area, factor in share.items():
                    new = row.copy()
                    new[numeric] = row[numeric] * factor
                    new["geography"], new["geography_level"] = area, level
                    new["notes"] = "; ".join(
                        filter(
                            None,
                            [
                                f"{factor:.3f} of national units, by MOE table {spec[0]} "
                                f"units in use per area",
                                row.notes if isinstance(row.notes, str) else None,
                            ],
                        )
                    )
                    rows.append(new)
    return pd.DataFrame(rows, columns=STOCK_COLUMNS)


def build_survival(sources, assumptions):
    """
    Share of the FY2023 stock of each technology still in use in later years.

    Uses the Weibull survival curve of the stock (central, low and high mean
    lifetime). The age structure comes from annual shipments where available
    (also for technologies whose stock is taken from the survey); otherwise
    constant annual installations are assumed. Units installed after FY2023
    are not counted.
    """
    shipments = sources["hptcj_shipments"]
    shape = _assumption(assumptions, "*", "weibull_shape").value_num
    rows = []
    for technology, (*_, model_tech) in TECHNOLOGY_MAP.items():
        if model_tech is None:
            continue
        life = _assumption(assumptions, technology, "mean_lifetime")
        if technology in set(shipments.technology):
            series, basis = annual_shipments(shipments, technology), SHIPMENTS
        else:
            series, basis = None, "steady state"
        for year in SURVIVAL_YEARS:
            share = {
                b: surviving_share(
                    life[b], REFERENCE_YEAR, year, shape, shipments=series
                )
                for b in BOUNDS
            }
            rows.append(
                dict(
                    technology=technology,
                    year=year,
                    surviving_share=share["value_num"],
                    surviving_share_low=share["low_num"],
                    surviving_share_high=share["high_num"],
                    basis=basis,
                )
            )
    survival = pd.DataFrame(rows, columns=SURVIVAL_COLUMNS)
    share_columns = [c for c in SURVIVAL_COLUMNS if c.startswith("surviving")]
    survival[share_columns] = survival[share_columns].round(4)
    return survival


# --- Heat production -------------------------------------------------------


def build_heat_production(sources, assumptions):
    """
    Residential final energy and useful heat by fuel and end use, FY2023.

    Energy per household (HPTCJ section 7, from EDMC) times households.
    Useful heat applies a conversion efficiency per fuel; electricity is not
    converted, because its split between heat pumps (COP > 1) and resistive
    heating is unknown.
    """
    end_use = sources["hptcj_end_use"]
    households = _assumption(assumptions, "*", "households")
    carriers = {
        "electricity": "electricity",
        "solar": "solar thermal",
        "coal etc.": "coal and other",
        "city gas": "gas",
        "LPG": "oil",
        "kerosene": "oil",
    }
    rows = []
    for _, r in end_use.iterrows():
        gwh = {b: r.mcal_per_household * KWH_PER_MCAL * households[b] for b in BOUNDS}
        row = dict(
            reference_year=REFERENCE_YEAR,
            geography="JP",
            sector="residential",
            end_use=r.end_use,
            fuel=r.fuel,
            model_carrier=carriers[r.fuel],
            final_energy_gwh=gwh["value_num"],
            final_energy_low_gwh=gwh["low_num"],
            final_energy_high_gwh=gwh["high_num"],
            source_id=f"{r.source_id}; assumptions.csv",
        )
        try:
            eff = _assumption(assumptions, r.fuel, "conversion_efficiency")
            row.update(
                conversion_efficiency=eff.value_num,
                useful_heat_gwh=gwh["value_num"] * eff.value_num,
                useful_heat_low_gwh=gwh["low_num"] * eff.low_num,
                useful_heat_high_gwh=gwh["high_num"] * eff.high_num,
            )
        except KeyError:
            row["notes"] = (
                "useful heat not estimated: heat pump / resistive split unknown"
            )
        rows.append(row)
    df = pd.DataFrame(rows)
    df[[c for c in df.columns if c.endswith("_gwh")]] = df.filter(like="_gwh").round(0)
    return df


# --- Entry point -----------------------------------------------------------


def build(files, data_dir, output_dir):
    """
    Build the dataset from the source files and the inputs in ``data_dir``
    (``assumptions.csv``), writing to ``output_dir``.

    ``files`` maps (data inventory entry, version) to the local file path.
    Outputs:

    - ``heating_stock.csv``: stock and capacity by technology and area.
    - ``heat_production.csv``: residential final energy and useful heat.
    - ``survival.csv``: share of the stock still in use in later years.
    - ``extracts/``: source tables as parsed, for inspection.
    """
    sources = load_sources(files)
    assumptions = load_assumptions(data_dir / "assumptions.csv")

    (output_dir / "extracts").mkdir(parents=True, exist_ok=True)
    for name, df in sources.items():
        df.to_csv(output_dir / "extracts" / f"{name}.csv", index=False)

    build_stock(sources, assumptions).to_csv(
        output_dir / "heating_stock.csv", index=False
    )
    build_heat_production(sources, assumptions).to_csv(
        output_dir / "heat_production.csv", index=False
    )
    build_survival(sources, assumptions).to_csv(
        output_dir / "survival.csv", index=False
    )

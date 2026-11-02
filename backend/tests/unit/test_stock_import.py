"""The stock count file, read without a database."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from app.seed import ASSET_TYPES, RETIRED_TYPE_MERGES
from app.services.stock_import import StockCountError, default_count_path, read_count_file


@pytest.mark.unit
def test_the_october_count_has_every_sheet_line_and_151_units():
    lines = read_count_file(default_count_path())

    assert len(lines) == 40  # 39 sheet lines; NET CABLE is split into its bundle and small bundles
    assert sum(line.quantity for line in lines) == 151
    assert len({line.type_code for line in lines}) == 35


@pytest.mark.unit
def test_the_count_uses_only_types_the_app_already_has():
    codes = {line.type_code for line in read_count_file(default_count_path())}
    retired = {old for _keep, _name, olds in RETIRED_TYPE_MERGES for old in olds}

    assert codes <= {code for code, _name in ASSET_TYPES}
    assert not codes & retired


@pytest.mark.unit
def test_wireless_mice_adapters_and_lenovo_chargers_go_into_their_main_types():
    lines = read_count_file(default_count_path())
    by_item = {line.sheet_item: line for line in lines}

    mice = Counter()
    for line in lines:
        if line.type_code == "MOUSE":
            mice[line.connection_type] += line.quantity
    assert mice == {"Wired": 5, "Wireless": 1}
    assert by_item["mouse wirless"].specs == {"connection_type": "Wireless"}
    assert (by_item["adapter AC 5V"].type_code, by_item["adapter AC 5V"].model) == ("ADAPTER", "AC 5V")
    assert (by_item["adapter AC 12"].type_code, by_item["adapter AC 12"].model) == ("ADAPTER", "AC 12V")
    assert (by_item["lenvo charger"].type_code, by_item["lenvo charger"].brand) == ("CHARGE", "Lenovo")
    assert by_item["D LINK 24 PORT PATCH PANEL"].specs == {"ports": "24"}


@pytest.mark.unit
def test_every_problem_in_a_file_is_reported_together(tmp_path: Path):
    path = tmp_path / "count.csv"
    path.write_text(
        "sheet_item,type_code,quantity,connection_type\n"
        "mouse,MOUSE,two,\n"
        ",,,\n"
        "keyboard,KEYBD,0,\n"
        "wifi mouse,MOUSE,1,Wifi\n"
        "cable,,3,\n",
        encoding="utf-8",
    )

    with pytest.raises(StockCountError) as caught:
        read_count_file(path)

    problems = caught.value.problems
    assert len(problems) == 4
    assert "Row 2 (mouse): quantity" in problems[0]
    assert "Row 4 (keyboard): quantity" in problems[1]
    assert "Row 5 (wifi mouse): connection_type" in problems[2]
    assert "Row 6 (cable): type_code is empty" in problems[3]


@pytest.mark.unit
def test_a_file_without_the_required_columns_is_refused(tmp_path: Path):
    path = tmp_path / "count.csv"
    path.write_text("item,qty\nmouse,5\n", encoding="utf-8")

    with pytest.raises(StockCountError, match="type_code"):
        read_count_file(path)

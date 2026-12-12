"""Regression check: the SLS401 is an independent schematic palette item."""

from optolayout.model import SCH_KINDS


def test_white_light_source_has_its_own_palette_kind():
    assert "white_light" in SCH_KINDS
    assert SCH_KINDS["white_light"] == ("White light source", "WLS", ["white_light"])
    assert "white_light" not in SCH_KINDS["laser"][2]

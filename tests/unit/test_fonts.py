from learnlib.parsers.base import ParseOptions


def test_configured_font_names_are_compared_without_case_or_spaces():
    options = ParseOptions(preeti_fonts=("Preeti",), legacy_fonts=("PCS Nepali", ""))
    assert options.font_kind("ABCDEF+Preeti-Bold") == "preeti"
    assert options.font_kind("PCSNepali") == "legacy"
    assert options.font_kind("Mukta") is None

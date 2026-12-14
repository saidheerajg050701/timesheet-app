"""Names and dates as a company's own file writes them (Change 18, D-210)."""

from datetime import date

import pytest

from apps.directory.services.file_values import (
    DAY_FIRST,
    MONTH_FIRST,
    NotADate,
    column_order,
    needs_order,
    readings,
    split_name,
    to_date,
)


def test_full_names_are_split_sensibly():
    """T-430: a full name becomes first and last name: the last word is the last name, with the
    particles before it and a suffix after it; "Last, First" goes by the comma; extra spaces
    don't count; one word alone is refused (D-210)."""
    assert split_name("Ada Example") == ("Ada", "Example")
    assert split_name("  Mary   Ann  Smith ") == ("Mary Ann", "Smith")
    assert split_name("Ludwig van Beethoven") == ("Ludwig", "van Beethoven")
    assert split_name("Juan de la Cruz") == ("Juan", "de la Cruz")
    assert split_name("Bo Sample Jr.") == ("Bo", "Sample Jr.")
    assert split_name("Placeholder, Ivy Rose") == ("Ivy Rose", "Placeholder")
    for one in ("Cher", "", "Smith,", ", Ada"):
        with pytest.raises(ValueError, match="first and a last name"):
            split_name(one)


def test_dates_in_the_usual_ways():
    """T-431: dates are read as Excel cells (2026-04-03), Excel day numbers, 2026-04-03,
    3 Apr 2026, April 3, 2026 and 03-Apr-2026 whatever the order setting; 03/04/2026 and 3.4.26
    mean two days, 13/04/2026 only one, 05/05/2026 the same either way; a column's order comes
    from the values that show it, values written both ways are a conflict; impossible dates are
    no date (D-210)."""
    april_3 = date(2026, 4, 3)
    for text in ("2026-04-03", "2026-04-03 08:00:00", "46115", "3 Apr 2026", "April 3, 2026",
                 "03-Apr-2026", "Apr 3 2026"):  # fmt: skip
        assert to_date(text, None) == april_3, text
    assert readings("03/04/2026") == {DAY_FIRST: april_3, MONTH_FIRST: date(2026, 3, 4)}
    assert to_date("3.4.26", DAY_FIRST) == april_3 and to_date("4-3-2026", MONTH_FIRST) == april_3
    assert readings("13/04/2026") == {DAY_FIRST: date(2026, 4, 13)}
    assert readings("05/05/2026") == {"": date(2026, 5, 5)}
    for impossible in ("31/02/2026", "soon", "2026-13-01", "32 Jan 2026", "Smarch 3, 2026"):
        with pytest.raises(NotADate):
            to_date(impossible, DAY_FIRST)
    with pytest.raises(NotADate):
        to_date("03/04/2026", None)  # two meanings and no order

    assert column_order(["03/04/2026", "11/09/2020"]) == (None, False)
    assert needs_order(["2026-01-01", "03/04/2026"]) == "03/04/2026"
    assert needs_order(["2026-01-01", "13/04/2026"]) is None
    assert column_order(["03/04/2026", "25/12/2020"]) == (DAY_FIRST, False)
    assert column_order(["12/25/2020", "2026-01-01"]) == (MONTH_FIRST, False)
    assert column_order(["13/04/2026", "04/13/2026"]) == (None, True)

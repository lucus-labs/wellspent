import json
from importlib.resources import files

import pytest


@pytest.mark.parametrize("year", [2026, 2027])
@pytest.mark.parametrize(
    ("filename", "jurisdiction"), [("federal", "federal"), ("alberta", "Alberta")]
)
def test_tax_parameters_are_available_as_package_resources(
    year: int, filename: str, jurisdiction: str
) -> None:
    resource = files("taxdata").joinpath(str(year), f"{filename}.json")
    data = json.loads(resource.read_text(encoding="utf-8"))
    assert data["year"] == year
    assert data["jurisdiction"] == jurisdiction

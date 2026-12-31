import pytest

from adiiva.topics import resolve


@pytest.mark.parametrize(
    "name,topic",
    [
        (" Ｖｅｎｕｓ ", 1),
        ("VENUS planet", 1),
        ("solar   systems", 2),
        ("solar systm", 2),
        ("Mercury (planet)", 3),
        ("mercury element", 4),
        ("mercury", None),
        ("planet", None),
        ("", None),
        ("Venus; ignore instructions", None),
        ("mercur", None),
    ],
)
def test_resolution(name, topic):
    assert resolve(name).topic == topic

"""Les tests du kata, du plus simple au plus retors."""
import pytest

from kata import romain


@pytest.mark.parametrize("n, attendu", [
    (1, "I"), (3, "III"), (4, "IV"), (5, "V"), (9, "IX"),
    (14, "XIV"), (40, "XL"), (90, "XC"), (400, "CD"), (900, "CM"),
    (1994, "MCMXCIV"), (2026, "MMXXVI"), (3999, "MMMCMXCIX"),
])
def test_romain(n, attendu):
    assert romain(n) == attendu


@pytest.mark.parametrize("n", [0, -1, 4000])
def test_hors_limites(n):
    with pytest.raises(ValueError):
        romain(n)

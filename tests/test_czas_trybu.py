"""Testy rygorystycznej walidacji czas_trybu_pracy (zakres 15m - 48h)."""
from datetime import timedelta
from unittest.mock import MagicMock
import pytest
import voluptuous as vol

from custom_components.grzewca_zadupia import waliduj_czas_trybu_pracy
from custom_components.grzewca_zadupia.grzewca_manager import GrzewcaManager

# =====================================================================
# 1. TESTY POPRAWNYCH WARTOŚCI (ZAKRES 15m - 48h)
# =====================================================================

def test_walidacja_dolna_granica_15m():
    """Wartość 15 minut jest dolną granicą i musi przejść."""
    assert waliduj_czas_trybu_pracy(15) == timedelta(minutes=15)
    assert waliduj_czas_trybu_pracy("00:15:00") == timedelta(minutes=15)


def test_walidacja_gorna_granica_48h():
    """Wartość 48 godzin (2880 minut) jest górną granicą i musi przejść."""
    assert waliduj_czas_trybu_pracy(2880) == timedelta(hours=48)
    assert waliduj_czas_trybu_pracy("48:00:00") == timedelta(hours=48)


def test_walidacja_poprawna_encja_ha():
    """Nazwa encji HA (z kropką) przechodzi walidację bez zmian."""
    assert waliduj_czas_trybu_pracy("input_number.czas_wymuszenia") == "input_number.czas_wymuszenia"


# =====================================================================
# 2. TESTY ODRZUCANIA WARTOŚCI SPOZA ZAKRESU LUB ZŁYCH TYPÓW
# =====================================================================

def test_walidacja_odrzuca_ponizej_15m():
    """Czas 10 minut (poniżej 15m) musi rzucić vol.Invalid."""
    with pytest.raises(vol.Invalid, match="od 15 minut do 48 godzin"):
        waliduj_czas_trybu_pracy(10)

    with pytest.raises(vol.Invalid, match="od 15 minut do 48 godzin"):
        waliduj_czas_trybu_pracy("00:10:00")


def test_walidacja_odrzuca_powyzej_48h():
    """Czas 50 godzin (powyżej 48h) musi rzucić vol.Invalid."""
    with pytest.raises(vol.Invalid, match="od 15 minut do 48 godzin"):
        waliduj_czas_trybu_pracy("50:00:00")

    with pytest.raises(vol.Invalid, match="od 15 minut do 48 godzin"):
        waliduj_czas_trybu_pracy(3000)


def test_walidacja_odrzuca_string_cyfrowy():
    """String '45' musi rzucić vol.Invalid."""
    with pytest.raises(vol.Invalid, match="nie może być samą cyfrą"):
        waliduj_czas_trybu_pracy("45")


def test_walidacja_odrzuca_float():
    """Wartość float 45.0 musi rzucić vol.Invalid."""
    with pytest.raises(vol.Invalid, match="nie może być liczbą float"):
        waliduj_czas_trybu_pracy(45.0)


def test_walidacja_odrzuca_bool():
    """Wartość logiczna True/False musi rzucić vol.Invalid."""
    with pytest.raises(vol.Invalid, match="nie może być wartością logiczną"):
        waliduj_czas_trybu_pracy(True)


# =====================================================================
# 3. TEST MANAGER GRZEWCA
# =====================================================================

def test_pobierz_czas_trybu_z_timedelta():
    """GrzewcaManager operuje na zwalidowanym obiekcie timedelta."""
    mock_hass = MagicMock()
    config = {
        "piec_switch": "switch.piec",
        "czas_trybu_pracy": timedelta(minutes=45),
        "hastereza": 0.2,
        "strefy": [],
    }
    manager = GrzewcaManager(mock_hass, config)
    assert manager.pobierz_czas_trybu_pracy() == timedelta(minutes=45)

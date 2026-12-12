import sys
from pathlib import Path
import pytest

# Dodanie ścieżki projektu
sys.path.insert(0, str(Path(__file__).parent.parent))

# 1. Najpierw załadowanie integracji (aktywuje podmianę w Home Assistant)
from custom_components.grzewca_zadupia import CONFIG_SCHEMA, DOMAIN

# 2. Dopiero teraz import voluptuous – odwoła się do właściwego typu wyjątku
import voluptuous as vol


def test_valid_config():
    """Test 1: Poprawna konfiguracja z dwiema strefami."""
    config = {
        DOMAIN: {
            "piec_switch": "switch.symulator_piec",
            "strefy": [
                {
                    "nazwa": "Salon",
                    "czujnik_temp": "sensor.symulator_temp_salon",
                    "nastawa_temp": "input_number.target_salon",
                },
                {
                    "nazwa": "Sypialnia",
                    "czujnik_temp": "sensor.symulator_temp_sypialnia",
                    "nastawa_temp": "input_number.target_sypialnia",
                },
            ],
        }
    }
    validated = CONFIG_SCHEMA(config)
    assert validated[DOMAIN]["piec_switch"] == "switch.symulator_piec"
    assert len(validated[DOMAIN]["strefy"]) == 2


def test_invalid_entity_id():
    """Test 2: Niepoprawny entity_id odrzucany przez Voluptuous."""
    bad_config = {
        DOMAIN: {
            "piec_switch": "invalid_entity_id_without_domain",
            "strefy": [],
        }
    }
    with pytest.raises(vol.Invalid):
        CONFIG_SCHEMA(bad_config)

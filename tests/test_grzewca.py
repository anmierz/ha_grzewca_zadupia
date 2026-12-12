import sys
from pathlib import Path
from unittest.mock import MagicMock, Mock
import pytest

# Dodanie ścieżki projektu
sys.path.insert(0, str(Path(__file__).parent.parent))

# 1. Najpierw załadowanie integracji (aktywuje podmianę w Home Assistant)
from custom_components.grzewca_zadupia import CONFIG_SCHEMA, DOMAIN, GrzewcaManager

# 2. Dopiero teraz import voluptuous – odwoła się do właściwego typu wyjątku
import voluptuous as vol


def test_valid_config():
    """Test 1: Poprawna konfiguracja z domyślną oraz własną histerezą."""
    config = {
        DOMAIN: {
            "piec_switch": "switch.symulator_piec",
            "histereza": 0.3,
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
    assert validated[DOMAIN]["histereza"] == 0.3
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


def test_histereza_i_logika_or():
    """Test 3: Weryfikacja symetrycznej histerezy (+/- 0.2°C) i logicznego OR dla pieca."""
    mock_hass = MagicMock()

    states_dict = {
        "switch.symulator_piec": Mock(state="off"),
        "sensor.temp_salon": Mock(state="20.0"),
        "input_number.target_salon": Mock(state="20.0"),
        "sensor.temp_sypialnia": Mock(state="21.0"),
        "input_number.target_sypialnia": Mock(state="20.0"),
    }

    def get_state(entity_id):
        return states_dict.get(entity_id)

    mock_hass.states.get.side_effect = get_state

    conf = {
        "piec_switch": "switch.symulator_piec",
        "histereza": 0.2,
        "strefy": [
            {
                "nazwa": "Salon",
                "czujnik_temp": "sensor.temp_salon",
                "nastawa_temp": "input_number.target_salon",
            },
            {
                "nazwa": "Sypialnia",
                "czujnik_temp": "sensor.temp_sypialnia",
                "nastawa_temp": "input_number.target_sypialnia",
            },
        ],
    }

    manager = GrzewcaManager(mock_hass, conf)

    # 1. Temp 20.0°C przy nastawie 20.0°C -> brak dolnej granicy (19.8°C), piec wyłączony
    potrzeba = manager.aktualizuj_i_przelicz()
    assert potrzeba is False
    assert manager.stany_stref["Salon"] is False

    # 2. Temp spada do 19.8°C (20.0 - 0.2) -> start Salonu, piec włączony
    states_dict["sensor.temp_salon"].state = "19.8"
    potrzeba = manager.aktualizuj_i_przelicz()
    assert potrzeba is True
    assert manager.stany_stref["Salon"] is True
    mock_hass.services.async_call.assert_called_with("switch", "turn_on", {"entity_id": "switch.symulator_piec"})

    # 3. Temp rośnie do 20.1°C -> wewnątrz histerezy (< 20.2°C), nadal grzejemy
    states_dict["sensor.temp_salon"].state = "20.1"
    states_dict["switch.symulator_piec"].state = "on"
    potrzeba = manager.aktualizuj_i_przelicz()
    assert potrzeba is True
    assert manager.stany_stref["Salon"] is True

    # 4. Temp rośnie do 20.2°C (20.0 + 0.2) -> wyłączenie Salonu, piec wyłączony
    states_dict["sensor.temp_salon"].state = "20.2"
    potrzeba = manager.aktualizuj_i_przelicz()
    assert potrzeba is False
    assert manager.stany_stref["Salon"] is False
    mock_hass.services.async_call.assert_called_with("switch", "turn_off", {"entity_id": "switch.symulator_piec"})

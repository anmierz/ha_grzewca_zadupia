import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock
from custom_components.grzewca_zadupia.const import TrybOgrzewania
from custom_components.grzewca_zadupia.grzewca_manager import GrzewcaManager


def test_tryb_wymuszony_wlacza_piec():
    mock_hass = MagicMock()
    mock_hass.services.async_call = AsyncMock()
    config = {"piec_switch": "switch.piec_test", "czas_trybu_pracy": 15, "strefy": []}
    
    manager = GrzewcaManager(mock_hass, config)
    manager._obecny_tryb = TrybOgrzewania.WYMUSZONE

    asyncio.run(manager.async_aktualizuj_i_przelicz())

    mock_hass.services.async_call.assert_called_once_with(
        "switch", "turn_on", {"entity_id": "switch.piec_test"}, blocking=True
    )

@pytest.mark.asyncio
async def test_tryb_lato_wylacza_piec():
    mock_hass = MagicMock()
    mock_hass.services.async_call = AsyncMock()

    # 1. Symulujemy, że przed zmianą trybu piec był włączony w Home Assistant
    mock_state = MagicMock()
    mock_state.state = "on"
    mock_hass.states.get.return_value = mock_state

    config = {"piec_switch": "switch.piec_test", "czas_trybu_pracy": 15, "strefy": []}
    
    manager = GrzewcaManager(mock_hass, config)
    manager._obecny_tryb = TrybOgrzewania.LATO

    # 2. Wywołujemy asynchroniczne przeliczenie
    await manager.async_aktualizuj_i_przelicz()

    # 3. Teraz sterownik zauważy zmianę z "on" na "off" i wywoła usługę:
    mock_hass.services.async_call.assert_called_once_with(
        "switch", "turn_off", {"entity_id": "switch.piec_test"}, blocking=True
    )

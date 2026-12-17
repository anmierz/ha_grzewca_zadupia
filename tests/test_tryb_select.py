"""Testy jednostkowe dla encji wyboru trybu GrzewcaTrybSelect."""
from unittest.mock import AsyncMock, MagicMock
import asyncio
import pytest

from custom_components.grzewca_zadupia.const import OPCJE_TRYBU, TrybOgrzewania
from custom_components.grzewca_zadupia.tryb_select import GrzewcaTrybSelect


@pytest.fixture
def mock_manager():
    """Atrapa (mock) klasy GrzewcaManager z asynchroniczną metodą async_ustaw_tryb."""
    manager = MagicMock()
    manager.async_ustaw_tryb = AsyncMock()
    return manager


def test_inicjalizacja_encji(mock_manager):
    """Sprawdza domyślny stan i dostępne opcje encji."""
    select = GrzewcaTrybSelect(mock_manager)

    assert select.current_option == TrybOgrzewania.AUTOMAT
    assert select.options == OPCJE_TRYBU
    assert select.unique_id == "grzewca_zadupia_tryb_pracy"


def test_wybor_poprawnej_opcji_z_gui(mock_manager):
    """Sprawdza zmianę opcji przez GUI i powiadomienie managera."""
    select = GrzewcaTrybSelect(mock_manager)
    # Mockujemy metodę zapisującą stan w HA, aby test nie wymagał działającej instancji HA
    select.async_write_ha_state = MagicMock()

    asyncio.run(select.async_select_option(TrybOgrzewania.WYMUSZONE))

    assert select.current_option == TrybOgrzewania.WYMUSZONE
    mock_manager.async_ustaw_tryb.assert_called_once_with(TrybOgrzewania.WYMUSZONE)
    select.async_write_ha_state.assert_called_once()


def test_wybor_niepoprawnej_opcji_z_gui(mock_manager):
    """Sprawdza odrzucenie nieistniejącego trybu."""
    select = GrzewcaTrybSelect(mock_manager)
    select.async_write_ha_state = MagicMock()

    asyncio.run(select.async_select_option("NieznanyTryb"))

    # Stan nie powinien się zmienić, a manager nie powinien zostać wywołany
    assert select.current_option == TrybOgrzewania.AUTOMAT
    mock_manager.async_ustaw_tryb.assert_not_called()
    select.async_write_ha_state.assert_not_called()


def test_zmiana_stanu_przez_manager_po_timerze(mock_manager):
    """Sprawdza przestawienie stanu encji przez kod managera po upływie timera."""
    select = GrzewcaTrybSelect(mock_manager)
    select.schedule_update_ha_state = MagicMock()

    # Symulujemy, że najpierw był inny tryb
    select._attr_current_option = TrybOgrzewania.WYMUSZONE

    # Manager przywraca Automat po upływie czasu
    select.ustaw_stan_z_kodem(TrybOgrzewania.AUTOMAT)

    assert select.current_option == TrybOgrzewania.AUTOMAT
    select.schedule_update_ha_state.assert_called_once()

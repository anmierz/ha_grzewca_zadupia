"""Obsługa encji wyboru trybu ogrzewania (SelectEntity) dla Home Assistanta."""
import logging
from homeassistant.components.select import SelectEntity
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.core import HomeAssistant

from .const import OPCJE_TRYBU, TrybOgrzewania

_LOGGER = logging.getLogger(__name__)


class GrzewcaTrybSelect(SelectEntity, RestoreEntity):
    """Encja rozwijanej listy trybów pracy dla integracji Grzewca Zadupia."""

    _attr_has_entity_name = True
    _attr_name = "Tryb pracy ogrzewania"
    _attr_unique_id = "grzewca_zadupia_tryb_pracy"
    _attr_icon = "mdi:thermostat"

    def __init__(self, manager):
        """Inicjalizacja encji wyboru trybu."""
        self._manager = manager
        # Definiujemy dostępne opcje w menu rozwijanym
        self._attr_options = OPCJE_TRYBU
        # Domyślny stan przy uruchomieniu
        self._attr_current_option = TrybOgrzewania.AUTOMAT

    async def async_added_to_hass(self) -> None:
        """Wywoływane przy dodawaniu encji do HA - odzyskuje zapamiętany stan."""
        await super().async_added_to_hass()

        # Pobieramy ostatni zapisany stan z pamięci Home Assistanta
        last_state = await self.async_get_last_state()

        if last_state and last_state.state in self.options:
            if last_state.state == TrybOgrzewania.LATO.value:
                docelowy_tryb = TrybOgrzewania.LATO.value
            else:
                # Każdy inny/tymczasowy tryb po restarcie wraca bezpiecznie do Automatu
                # Inaczej trzeba odtwarzać stan timera albo przypisać wartość inicjalną.
                # Oba rozwiązania to sporo roboty.
                docelowy_tryb = TrybOgrzewania.AUTOMAT.value

            self._attr_current_option = docelowy_tryb
            await self._manager.async_ustaw_tryb(docelowy_tryb)

    @property
    def current_option(self) -> str:
        """Zwraca aktualnie wybrany tryb."""
        return self._attr_current_option

    async def async_select_option(self, option: str) -> None:
        """Wywoływane, gdy użytkownik zmieni opcję w GUI lub przez automatyzację."""
        if option not in self._attr_options:
            _LOGGER.error("Nieprawidłowy tryb: %s", option)
            return

        _LOGGER.info("Zmieniono tryb ogrzewania na: %s", option)
        self._attr_current_option = option
        self.async_write_ha_state()

        # Powiadamiamy GrzewcaManager o zmianie trybu (np. uruchomienie timera)
        await self._manager.async_ustaw_tryb(option)

    def ustaw_stan_z_kodem(self, nowy_tryb: str) -> None:
        """Pozwala managerowi zmienić stan w GUI po upływie timera (np. powrót do Automat)."""
        if nowy_tryb in self._attr_options:
            self._attr_current_option = nowy_tryb
            self.schedule_update_ha_state()

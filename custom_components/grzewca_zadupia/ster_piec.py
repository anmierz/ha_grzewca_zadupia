"""Sterownik pieca z obsługą stanów docelowych i zabezpieczeniem czasowym."""

import asyncio
import logging
from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_call_later

_LOGGER = logging.getLogger(__name__)


class SterownikPieca:
    """Klasa zarządzająca przełącznikiem pieca z zabezpieczeniem czasowym i stanem docelowym."""

    def __init__(
        self,
        hass: HomeAssistant,
        piec_switch: str,
        min_czas_dzialania: int = 180,
        min_czas_postoju: int = 180,
    ):
        self.hass = hass
        self.piec_switch = piec_switch
        self.min_czas_dzialania = min_czas_dzialania
        self.min_czas_postoju = min_czas_postoju

        self._stan_aktualny: bool = False
        self._docelowy_stan: bool = False
        self._blokada_czasowa: bool = False
        self._unsub_timer = None
        self._lock = asyncio.Lock()

    async def async_ustaw_stan(self, nowy_stan: bool) -> None:
        """Ustawia pożądany stan docelowy i dokonuje przeliczenia."""
        async with self._lock:
            self._docelowy_stan = nowy_stan
            await self._async_sprawdz_i_przelacz()

    def _pobierz_stan_z_ha(self) -> bool:
        """Odczytuje rzeczywisty stan encji z Home Assistanta."""
        state_obj = self.hass.states.get(self.piec_switch)
        if state_obj is not None:
            return state_obj.state == "on"
        return self._stan_aktualny if self._stan_aktualny is not None else False

    async def _async_sprawdz_i_przelacz(self) -> None:
        """Sprawdza stan docelowy i wykonuje przełączenie, jeśli brak blokady."""
        if self._blokada_czasowa:
            return

        # Pobieramy stan z HA, a nie tylko z lokalnej pamięci
        aktualny = self._pobierz_stan_z_ha()

        # Jeśli stan w HA już jest zgodny z docelowym, aktualizujemy naszą zmienną i wychodzimy
        if aktualny == self._docelowy_stan:
            self._stan_aktualny = aktualny
            return

        # Przełączamy fizyczny stan
        self._stan_aktualny = self._docelowy_stan
        self._blokada_czasowa = True

        service = "turn_on" if self._stan_aktualny else "turn_off"
        await self.hass.services.async_call(
            "homeassistant",  # Ogarnie switch ale też input_boolean na etapie testów
            service,
            {"entity_id": self.piec_switch},
            blocking=True,
        )

        # Uruchamiamy odpowiedni timer minimalnego czasu
        czas_blokady = (
            self.min_czas_dzialania if self._stan_aktualny else self.min_czas_postoju
        )
        self._unsub_timer = async_call_later(
            self.hass,
            czas_blokady,
            self._async_odblokuj_i_przelicz,
        )

    async def _async_odblokuj_i_przelicz(self, _now) -> None:
        """Callback po wygaśnięciu timera blokady czasowej."""
        async with self._lock:
            self._blokada_czasowa = False
            self._unsub_timer = None
            _LOGGER.debug(
                "SterownikPieca: Koniec blokady czasowej. Weryfikacja stanu docelowego: %s",
                self._docelowy_stan,
            )
            await self._async_sprawdz_i_przelacz()

"""Sterownik przekaźnika pieca z ochroną przed wyścigami i zbyt częstym przełączaniem (short cycling)."""

import asyncio
import logging
from datetime import datetime, timedelta
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)


class SterownikPieca:
    """Odpowiada za bezpieczne sterowanie przekaźnikiem pieca z uwzględnieniem czasów min. pracy i postoju."""

    def __init__(
        self,
        hass: HomeAssistant,
        piec_switch: str,
        min_czas_dzialania: int = 180,  # w sekundach (domyślnie 3 minuty)
        min_czas_postoju: int = 180,    # w sekundach (domyślnie 3 minuty)
    ):
        self.hass = hass
        self.piec_switch = piec_switch
        self.min_czas_dzialania = timedelta(seconds=min_czas_dzialania)
        self.min_czas_postoju = timedelta(seconds=min_czas_postoju)

        self._ostatni_stan: bool | None = None
        self._czas_ostatniej_zmiany: datetime | None = None
        self._opozniony_task: asyncio.Task | None = None
        self._lock = asyncio.Lock()

    def czy_wlaczony(self) -> bool:
        """Odczytuje obecny stan pieca (z pamięci podręcznej lub ze stanu HA)."""
        if self._ostatni_stan is not None:
            return self._ostatni_stan

        stan = self.hass.states.get(self.piec_switch)
        if stan is not None:
            self._ostatni_stan = (stan.state == "on")
            return self._ostatni_stan
        return False

    async def async_ustaw_stan(self, wlaczyc: bool) -> None:
        """Zmienia stan pieca z uwzględnieniem minimalnych czasów pracy i postoju."""
        async with self._lock:
            # 1. Jeśli jest w toku odroczona zmiana stanu, anulujemy ją (nowe żądanie ma priorytet)
            if self._opozniony_task and not self._opozniony_task.done():
                _LOGGER.debug("Anulowanie wcześniej zaplanowanego odroczenia przełączenia pieca.")
                self._opozniony_task.cancel()
                self._opozniony_task = None

            stan_obecny = self.czy_wlaczony()

            # Jeśli obecny stan jest zgodny z żądanym -> brak akcji
            if stan_obecny == wlaczyc:
                _LOGGER.debug("Piec (%s) jest już w żądanym stanie: %s", self.piec_switch, wlaczyc)
                return

            now = dt_util.utcnow()

            # 2. Ochrona przed zbyt częstym przełączaniem (short-cycling)
            if self._czas_ostatniej_zmiany is not None:
                czas_od_zmiany = now - self._czas_ostatniej_zmiany

                # Chcemy WYŁĄCZYĆ piec, ale pracował zbyt krótko
                if not wlaczyc and czas_od_zmiany < self.min_czas_dzialania:
                    pozostalo = (self.min_czas_dzialania - czas_od_zmiany).total_seconds()
                    _LOGGER.info(
                        "🛡️ Ochrona pieca: Piec pracował dopiero %.0fs (min. %.0fs). Wyłączenie odroczone o %.0fs.",
                        czas_od_zmiany.total_seconds(),
                        self.min_czas_dzialania.total_seconds(),
                        pozostalo,
                    )
                    self._opozniony_task = asyncio.create_task(
                        self._wykonaj_opozniona_zmiane(wlaczyc=False, opoznienie_sekund=pozostalo)
                    )
                    return

                # Chcemy WŁĄCZYĆ piec, ale odpoczywał zbyt krótko
                if wlaczyc and czas_od_zmiany < self.min_czas_postoju:
                    pozostalo = (self.min_czas_postoju - czas_od_zmiany).total_seconds()
                    _LOGGER.info(
                        "🛡️ Ochrona pieca: Piec odpoczywał dopiero %.0fs (min. %.0fs). Włączenie odroczone o %.0fs.",
                        czas_od_zmiany.total_seconds(),
                        self.min_czas_postoju.total_seconds(),
                        pozostalo,
                    )
                    self._opozniony_task = asyncio.create_task(
                        self._wykonaj_opozniona_zmiane(wlaczyc=True, opoznienie_sekund=pozostalo)
                    )
                    return

            # 3. Brak ograniczeń czasowych -> przełączamy natychmiast
            await self._wykonaj_fizyczna_zmiane(wlaczyc)

    async def _wykonaj_opozniona_zmiane(self, wlaczyc: bool, opoznienie_sekund: float) -> None:
        """Czeka wyznaczony czas i wykonuje fizyczną zmianę stanu po odroczeniu."""
        try:
            await asyncio.sleep(opoznienie_sekund)
            async with self._lock:
                await self._wykonaj_fizyczna_zmiane(wlaczyc)
        except asyncio.CancelledError:
            _LOGGER.debug("Odroczona zmiana stanu pieca na %s została anulowana.", wlaczyc)

    async def _wykonaj_fizyczna_zmiane(self, wlaczyc: bool) -> None:
        """Wysyła komendę switch.turn_on / switch.turn_off do Home Assistanta."""
        usluga = "turn_on" if wlaczyc else "turn_off"
        akcja_str = "🚀 Włączam" if wlaczyc else "🛑 Wyłączam"

        _LOGGER.info("%s piec (%s)", akcja_str, self.piec_switch)
        try:
            await self.hass.services.async_call(
                "switch",
                usluga,
                {"entity_id": self.piec_switch},
                blocking=True,
            )
            self._ostatni_stan = wlaczyc
            self._czas_ostatniej_zmiany = dt_util.utcnow()
        except Exception as err:
            _LOGGER.error("Błąd podczas wysyłania komendy %s do pieca %s: %s", usluga, self.piec_switch, err)

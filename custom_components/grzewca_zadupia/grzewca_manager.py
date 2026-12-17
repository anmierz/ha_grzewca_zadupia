import logging
from .const import TrybOgrzewania
from datetime import timedelta

_LOGGER = logging.getLogger(__name__)

class GrzewcaManager:
    """Zarządza logiką stref ogrzewania i sterowaniem piecem z uwzględnieniem histerezy."""

    def __init__(self, hass, config):
        self.hass = hass
        self.piec_switch = config["piec_switch"]
        self.tryb_select = None
        self._czas_trybu_config = config["czas_trybu_pracy"]
        self.histereza = float(config.get("histereza", 0.2))
        self.strefy_config = config["strefy"]
        # Stan zapotrzebowania dla każdej strefy (True/False)
        self.stany_stref = {s["nazwa"]: False for s in self.strefy_config}
        # Zapamiętany docelowy stan pieca do ochrony przed wyścigami (Race Condition)
        self._docelowy_stan_pieca: bool | None = None

        # Domyślny stan przy uruchomieniu
        self._obecny_tryb = TrybOgrzewania.AUTOMAT
        self._timer_unsub = None  # Miejsce na uchwyt antywstrząsowy / odliczający timer

    def _pobierz_wartosc_float(self, entity_id: str) -> float | None:
        """Odczytuje wartość liczbową z encji HA z pełną diagnostyką przyczyn braku danych."""
        state = self.hass.states.get(entity_id)

        # 1. Brak encji w rejestrze HA -> błąd konfiguracji
        if state is None:
            _LOGGER.error(
                "❌ BŁĄD KONFIGURACJI: Encja '%s' nie istnieje w Home Assistant! "
                "Sprawdź poprawność encji w configuration.yaml.",
                entity_id
            )
            return None

        # 2. Encja istnieje, ale nie ma wartości -> brak komunikacji / start HA
        if state.state in ("unavailable", "unknown"):
            _LOGGER.warning(
                "⏳ Encja '%s' jest w stanie '%s'. Oczekiwanie na gotowość...",
                entity_id, state.state
            )
            return None

        # 3. SUKCES: Konwersja tekstu na liczbę float
        try:
            return float(state.state)
        except ValueError:
            _LOGGER.error(
                "❌ BŁĄD WARTOŚCI: Encja '%s' ma wartość '%s', której nie można przekonwertować na liczbę!",
                entity_id, state.state
            )
            return None

    async def async_ustaw_tryb(self, nowy_tryb: str) -> None:
        """Obsługuje zmianę trybu pracy zgłoszoną z GUI lub automatyzacji."""
        stary_tryb = self._obecny_tryb

        if stary_tryb == nowy_tryb:
            _LOGGER.debug("Tryb pracy się nie zmienił (nadal: %s)", nowy_tryb)
            return

        _LOGGER.info("🔥 Zmiana trybu pracy ogrzewania: '%s' ➔ '%s'", stary_tryb, nowy_tryb)
        self._obecny_tryb = nowy_tryb

        # TODO: Logika akcji dla poszczególnych trybów:
        # - Wymuszone / Zawieszone -> odpalenie timera na czas_trybu_pracy
        # - Automat / Lato -> anulowanie ewentualnego timera
        # - Przeliczenie stanu pieca: self.aktualizuj_i_przelicz()

    def pobierz_czas_trybu_pracy(self) -> timedelta:
        """Przelicza konfigurację lub encję HA na obiekt timedelta."""
        val = self._czas_trybu_config

        if isinstance(val, str) and "." in val:
            state_obj = self.hass.states.get(val)
            if state_obj is None or state_obj.state in ("unavailable", "unknown"):
                _LOGGER.warning("Brak odczytu encji czasu %s. Przyjmuję domyślnie 60 min.", val)
                return timedelta(minutes=60)

            # input_number (wartość stanu to liczba minut jako tekst)
            if val.startswith("input_number."):
                try:
                    minuty = int(state_obj.state)
                    return timedelta(minutes=minuty)
                except ValueError:
                    return timedelta(minutes=60)

            # timer (czas trwania pobieramy z atrybutu 'duration' lub stanu)
            elif val.startswith("timer."):
                duration_str = state_obj.attributes.get("duration", state_obj.state)
                try:
                    return cv.time_period(duration_str)
                except vol.Invalid:
                    return timedelta(minutes=60)

            # input_datetime (np. "01:30:00")
            elif val.startswith("input_datetime."):
                try:
                    return cv.time_period(state_obj.state)
                except vol.Invalid:
                    return timedelta(minutes=60)

        # Case 4A: Wartość została już sparsowana przez cv.time_period jako timedelta
        if isinstance(val, timedelta):
            return val

        # Case 4B: Podano czystą liczbę (int/float) -> traktujemy jako minuty
        if isinstance(val, (int, float)):
            return timedelta(minutes=val)

        return timedelta(minutes=60)

    def aktualizuj_i_przelicz(self) -> bool:
        """
        Przelicza zapotrzebowanie dla wszystkich stref z uwzględnieniem histerezy.
        Zwraca True jeśli przynajmniej jedna strefa wymaga grzania (logiczny OR).
        """
        przynajmniej_jedna_strefa_grzeje = False

        for strefa in self.strefy_config:
            nazwa = strefa["nazwa"]
            temp_aktualna = self._pobierz_wartosc_float(strefa["czujnik_temp"])
            temp_nastawiona = self._pobierz_wartosc_float(strefa["nastawa_temp"])

            # Jeśli brak odczytu, zachowujemy dotychczasowy stan strefy
            if temp_aktualna is None or temp_nastawiona is None:
                _LOGGER.warning("Brak odczytu dla strefy %s. Pomijam przeliczenie strefy.", nazwa)
                if self.stany_stref[nazwa]:
                    przynajmniej_jedna_strefa_grzeje = True
                continue

            stan_obecny = self.stany_stref[nazwa]

            # Logika pętli histerezy symetrycznej (+/- histereza)
            if not stan_obecny:
                # Strefa nie grzała -> włączamy jeśli temp <= nastawa - histereza
                if temp_aktualna <= (temp_nastawiona - self.histereza):
                    self.stany_stref[nazwa] = True
                    _LOGGER.info(
                        "🔥 Strefa [%s] wymaga grzania (Temp: %s°C <= %s°C)",
                        nazwa, temp_aktualna, temp_nastawiona - self.histereza
                    )
            else:
                # Strefa grzała -> wyłączamy dopiero gdy temp >= nastawa + histereza
                if temp_aktualna >= (temp_nastawiona + self.histereza):
                    self.stany_stref[nazwa] = False
                    _LOGGER.info(
                        "❄️ Strefa [%s] osiągnęła temperaturę (Temp: %s°C >= %s°C)",
                        nazwa, temp_aktualna, temp_nastawiona + self.histereza
                    )

            if self.stany_stref[nazwa]:
                przynajmniej_jedna_strefa_grzeje = True

        # Sterowanie piecem (Logiczny OR z ochroną przed wyścigami)
        if self._docelowy_stan_pieca is not None:
            piec_jest_wlaczony = self._docelowy_stan_pieca
        else:
            stan_pieca = self.hass.states.get(self.piec_switch)
            piec_jest_wlaczony = stan_pieca is not None and stan_pieca.state == "on"

        if przynajmniej_jedna_strefa_grzeje and not piec_jest_wlaczony:
            self._docelowy_stan_pieca = True
            _LOGGER.info("🚀 Włączam piec (%s) - przynajmniej jedna strefa wymaga ciepła.", self.piec_switch)
            self.hass.async_create_task(
                self.hass.services.async_call("homeassistant", "turn_on", {"entity_id": self.piec_switch})
            )
        elif not przynajmniej_jedna_strefa_grzeje and piec_jest_wlaczony:
            self._docelowy_stan_pieca = False
            _LOGGER.info("🛑 Wyłączam piec (%s) - żadna strefa nie zgłasza zapotrzebowania.", self.piec_switch)
            self.hass.async_create_task(
                self.hass.services.async_call("homeassistant", "turn_off", {"entity_id": self.piec_switch})
            )

        return przynajmniej_jedna_strefa_grzeje

import logging
from .const import TrybOgrzewania
from .ster_piec import SterownikPieca
from datetime import timedelta
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util  # Używamy oficjalnego modułu czasu HA

_LOGGER = logging.getLogger(__name__)

class GrzewcaManager:
    """Zarządza logiką stref ogrzewania i sterowaniem piecem z uwzględnieniem histerezy."""

    def __init__(self, hass, config):
        self.hass = hass
        self.piec_switch = config["piec_switch"]

        # Odczyt parametrów z konfiguracji (z domyślnym czasem 180 s = 3 minuty)
        min_dzialania = config.get("min_czas_dzialania_pieca", 180)
        min_postoju = config.get("min_czas_postoju_pieca", 180)

        self.sterownik_pieca = SterownikPieca(
            hass,
            self.piec_switch,
            min_czas_dzialania=min_dzialania,
            min_czas_postoju=min_postoju,
        )

        self.tryb_select = None
        self.czas_sensor = None
        self._czas_trybu_config = config["czas_trybu_pracy"]
        self.histereza = float(config.get("histereza", 0.2))
        self.strefy_config = config["strefy"]
        # Stan zapotrzebowania dla każdej strefy (True/False)
        self.stany_stref = {s["nazwa"]: False for s in self.strefy_config}
        # Zapamiętany docelowy stan pieca do ochrony przed wyścigami (Race Condition)
        self._docelowy_stan_pieca: bool | None = None

        # Domyślny stan przy uruchomieniu
        self._obecny_tryb = TrybOgrzewania.AUTOMAT
        self._unsub_timer = None  # Miejsce na uchwyt antywstrząsowy / odliczający timer

    def _anuluj_timer(self) -> None:
        """Anuluje obecnie uruchomiony timer, jeśli istnieje."""
        if self._unsub_timer is not None:
            _LOGGER.debug("Anulowanie dotychczasowego timera trybu pracy.")
            self._unsub_timer()
            self._unsub_timer = None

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
        """Obsługuje zmianę trybu pracy zgłoszoną z GUI, automatyzacji lub kodu."""
        stary_tryb = self._obecny_tryb

        # 1. Jeśli to ten sam tryb bezterminowy (Automat/Lato) -> nic nie robimy
        if stary_tryb == nowy_tryb and nowy_tryb in (TrybOgrzewania.AUTOMAT, TrybOgrzewania.LATO):
            _LOGGER.debug("Brak zmiany – integracja jest już w trybie bezterminowym '%s'.", nowy_tryb)
            return

        # 2. Dla pozostałych przypadków (zmiana trybu LUB restart timera w Wymuszone/Zawieszone)
        self._anuluj_timer()
        self._obecny_tryb = nowy_tryb

        if stary_tryb == nowy_tryb:
            _LOGGER.info("⏱️ Odnowienie timera dla trybu '%s'.", nowy_tryb)
        else:
            _LOGGER.info("🔥 Zmiana trybu pracy ogrzewania: '%s' ➔ '%s'", stary_tryb, nowy_tryb)

        # 3. Jeśli to tryb czasowy -> odpalamy timer na nowo
        if nowy_tryb in (TrybOgrzewania.WYMUSZONE, TrybOgrzewania.ZAWIESZONE):
            czas = self.pobierz_czas_trybu_pracy()
            
            # Obliczamy dokładny moment zakończenia w UTC
            czas_docelowy = dt_util.utcnow() + czas
            if self.czas_sensor:
                self.czas_sensor.ustaw_czas_docelowy(czas_docelowy)

            _LOGGER.info("⏱️ Uruchomiono timer dla trybu '%s' do: %s", nowy_tryb, czas_docelowy)

            async def _obsluz_koniec_timera(now):
                _LOGGER.info("⏱️ Czas trybu '%s' upłynął. Powrót do Automat.", nowy_tryb)
                self._unsub_timer = None
                if self.tryb_select:
                    self.tryb_select.ustaw_stan_z_kodem(TrybOgrzewania.AUTOMAT)
                await self.async_ustaw_tryb(TrybOgrzewania.AUTOMAT)

            self._unsub_timer = async_call_later(
                self.hass,
                czas.total_seconds(),
                _obsluz_koniec_timera,
            )
        else:
            # Dla trybów Automat i Lato kasujemy wartość w sensorze
            if self.czas_sensor:
                self.czas_sensor.ustaw_czas_docelowy(None)

        # 4. Przeliczamy stan
        self.aktualizuj_i_przelicz()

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

    def aktualizuj_i_przelicz_to_remove(self) -> bool:
        """
        Przelicza zapotrzebowanie dla wszystkich stref z uwzględnieniem histerezy.
        Zwraca True jeśli przynajmniej jedna strefa wymaga grzania (logiczny OR).
        """
        przynajmniej_jedna_strefa_grzeje = False

        _LOGGER.debug("🔄 [Przeliczanie] Aktualny tryb pracy: '%s'", self._obecny_tryb)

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

    async def async_aktualizuj_i_przelicz(self) -> None:
        """Wylicza potrzebę grzania (Tryb + Strefy) i przekazuje decyzję do sterownika pieca."""
        _LOGGER.debug("🔄 Przeliczanie stanu integracji (Tryb: %s)", self._obecny_tryb)

        potrzeba_grzania: bool = False

        # 1. Sprawdzenie nadrzędnego trybu pracy
        if self._obecny_tryb == TrybOgrzewania.WYMUSZONE:
            potrzeba_grzania = True
            _LOGGER.info("🔥 Tryb Wymuszone grzanie: Żądanie grzania = True")

        elif self._obecny_tryb in (TrybOgrzewania.ZAWIESZONE, TrybOgrzewania.LATO):
            potrzeba_grzania = False
            _LOGGER.info("❄️ Tryb %s: Żądanie grzania = False", self._obecny_tryb)

        else:
            # 2. Tryb AUTOMAT – wyliczamy strefy wg histerezy jak dotychczas
            potrzeba_grzania = self._wylicz_potrzebe_stref()
            _LOGGER.info("🤖 Tryb Automat: Żądanie grzania ze stref = %s", potrzeba_grzania)

        # 3. Przekazanie decyzji do Sterownika Pieca
        await self.sterownik_pieca.async_ustaw_stan(potrzeba_grzania)

    def _wylicz_potrzebe_stref(self) -> bool:
        """Przelicza symetryczną histerezę dla stref i zwraca True jeśli min. jedna strefa wymaga ciepła."""
        przynajmniej_jedna_strefa_grzeje = False

        for strefa in self.strefy_config:
            nazwa = strefa["nazwa"]
            temp_aktualna = self._pobierz_wartosc_float(strefa["czujnik_temp"])
            temp_nastawiona = self._pobierz_wartosc_float(strefa["nastawa_temp"])

            if temp_aktualna is None or temp_nastawiona is None:
                if self.stany_stref[nazwa]:
                    przynajmniej_jedna_strefa_grzeje = True
                continue

            stan_obecny = self.stany_stref[nazwa]

            if not stan_obecny:
                if temp_aktualna <= (temp_nastawiona - self.histereza):
                    self.stany_stref[nazwa] = True
                    _LOGGER.info("🔥 Strefa [%s] wymaga grzania (Temp: %s°C <= %s°C)", nazwa, temp_aktualna, temp_nastawiona - self.histereza)
            else:
                if temp_aktualna >= (temp_nastawiona + self.histereza):
                    self.stany_stref[nazwa] = False
                    _LOGGER.info("❄️ Strefa [%s] osiągnęła temperaturę (Temp: %s°C >= %s°C)", nazwa, temp_aktualna, temp_nastawiona + self.histereza)

            if self.stany_stref[nazwa]:
                przynajmniej_jedna_strefa_grzeje = True

        return przynajmniej_jedna_strefa_grzeje

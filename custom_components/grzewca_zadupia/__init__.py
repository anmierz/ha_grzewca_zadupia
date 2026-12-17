"""Integracja Grzewca Zadupia dla Home Assistant."""
import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv
from datetime import timedelta
from homeassistant.helpers.event import async_track_state_change_event

_LOGGER = logging.getLogger(__name__)

DOMAIN = "grzewca_zadupia"

MIN_CZAS_TRYBU = timedelta(minutes=15)
MAX_CZAS_TRYBU = timedelta(hours=48)


def waliduj_czas_trybu_pracy(value):
    """Rygorystyczna walidacja parametru czas_trybu_pracy w zakresie 15m - 48h."""

    # 1. Odrzucamy typ bool
    if isinstance(value, bool):
        raise vol.Invalid("Parametr 'czas_trybu_pracy' nie może być wartością logiczną (True/False).")

    # 2. Odrzucamy wartości float (np. 30.0)
    if isinstance(value, float):
        raise vol.Invalid("Parametr 'czas_trybu_pracy' nie może być liczbą float. Użyj liczby całkowitej int (np. 30) lub formatu '00:30:00'.")

    td_result = None

    # 3. Akceptujemy czysty int (interpretowany jako liczba minut)
    if type(value) is int:
        td_result = timedelta(minutes=value)

    # 4. Obsługa ciągów znaków (str)
    elif isinstance(value, str):
        val_str = value.strip()

        # Odrzucamy cyfry w stringu, np. "30"
        if val_str.isdigit():
            raise vol.Invalid("Parametr 'czas_trybu_pracy' w cudzysłowie nie może być samą cyfrą (np. '30'). Użyj liczby 30 bez cudzysłowu lub formatu '00:30:00'.")

        # Jeśli to encja HA (np. input_number.czas, timer.grzanie) - zwracamy ID encji
        if "." in val_str:
            return cv.entity_id(val_str)

        # W przeciwnym razie parsujemy format HH:MM:SS
        try:
            td_result = cv.time_period(val_str)
        except vol.Invalid:
            raise vol.Invalid("Nieprawidłowy format czasu w 'czas_trybu_pracy'. Użyj formatu 'HH:MM:SS' (np. '01:30:00').")

    # 5. Obiekt timedelta
    elif isinstance(value, timedelta):
        td_result = value
    else:
        td_result = cv.time_period(value)

    # 6. Weryfikacja zakresu (15 min - 48h)
    if td_result < MIN_CZAS_TRYBU or td_result > MAX_CZAS_TRYBU:
        raise vol.Invalid(
            f"Parametr 'czas_trybu_pracy' musi mieścić się w zakresie od 15 minut do 48 godzin (otrzymano: {td_result})."
        )

    return td_result


STREFA_SCHEMA = vol.Schema({
    vol.Required("nazwa"): cv.string,
    vol.Required("czujnik_temp"): cv.entity_id,
    vol.Required("nastawa_temp"): cv.entity_id,
})

CONFIG_SCHEMA = vol.Schema({
    DOMAIN: vol.Schema({
        vol.Required("piec_switch"): cv.entity_id,
        vol.Required("czas_trybu_pracy"): waliduj_czas_trybu_pracy,
        vol.Optional("histereza", default=0.2): vol.Coerce(float),
        vol.Required("strefy"): vol.All(cv.ensure_list, [STREFA_SCHEMA]),
    })
}, extra=vol.ALLOW_EXTRA)



class GrzewcaManager:
    """Zarządza logiką stref ogrzewania i sterowaniem piecem z uwzględnieniem histerezy."""

    def __init__(self, hass, config):
        self.hass = hass
        self.piec_switch = config["piec_switch"]
        self._czas_trybu_config = config["czas_trybu_pracy"]
        self.histereza = float(config.get("histereza", 0.2))
        self.strefy_config = config["strefy"]
        # Stan zapotrzebowania dla każdej strefy (True/False)
        self.stany_stref = {s["nazwa"]: False for s in self.strefy_config}
        # Zapamiętany docelowy stan pieca do ochrony przed wyścigami (Race Condition)
        self._docelowy_stan_pieca: bool | None = None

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


async def async_setup(hass, config):
    """Inicjalizacja komponentu Grzewca Zadupia."""
    conf = config.get(DOMAIN)
    if conf is None:
        return True

    manager = GrzewcaManager(hass, conf)
    hass.data[DOMAIN] = manager

    # Zbierzmy wszystkie encje do nasłuchiwania (czujniki i nastawy ze wszystkich stref)
    encji_do_nasluchu = []
    for strefa in conf["strefy"]:
        encji_do_nasluchu.append(strefa["czujnik_temp"])
        encji_do_nasluchu.append(strefa["nastawa_temp"])

    async def _obsluz_zmiane_stanu(event):
        """Reakcja na zmianę dowolnej encji czujnika lub nastawy."""
        _LOGGER.debug("Zdarzenie zmiany stanu dla encji w Grzewcy: %s", event.data.get("entity_id"))
        manager.aktualizuj_i_przelicz()

    # Rejestracja nasłuchiwacza zdarzeń w magistrali HA
    async_track_state_change_event(hass, encji_do_nasluchu, _obsluz_zmiane_stanu)

    # Pierwsze przeliczenie od razu przy starcie integracji
    manager.aktualizuj_i_przelicz()

    _LOGGER.info(
        "🔥 Integracja Grzewca Zadupia została pomyślnie załadowana. Nasłuchiwanie na %d encjach.",
        len(encji_do_nasluchu)
    )
    return True

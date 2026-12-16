"""Integracja Grzewca Zadupia dla Home Assistant."""
import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv
# Wymagane importy dla statycznych ścieżek HTTP i panelu bocznego:
from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig

from homeassistant.helpers.event import async_track_state_change_event


_LOGGER = logging.getLogger(__name__)

DOMAIN = "grzewca_zadupia"

STREFA_SCHEMA = vol.Schema({
    vol.Required("nazwa"): cv.string,
    vol.Required("czujnik_temp"): cv.entity_id,
    vol.Required("nastawa_temp"): cv.entity_id,
})

CONFIG_SCHEMA = vol.Schema({
    DOMAIN: vol.Schema({
        vol.Required("piec_switch"): cv.entity_id,
        vol.Optional("histereza", default=0.2): vol.Coerce(float),
        vol.Required("strefy"): vol.All(cv.ensure_list, [STREFA_SCHEMA]),
    })
}, extra=vol.ALLOW_EXTRA)


class GrzewcaManager:
    """Zarządza logiką stref ogrzewania i sterowaniem piecem z uwzględnieniem histerezy."""

    def __init__(self, hass, config):
        self.hass = hass
        self.piec_switch = config["piec_switch"]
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

    # Nowa asynchroniczna rejestracja ścieżki statycznej dla nowszych HA
    await hass.http.async_register_static_paths([
        StaticPathConfig(
            url_path="/grzewca_zadupia/grzewca-panel.js",
            path=hass.config.path("custom_components/grzewca_zadupia/grzewca-panel.js"),
            cache_headers=False,  # <--- Wyłącza cache podczas dewelopowania!
        )
    ])

    # Rejestracja panelu bocznego dla custom Web Component
    frontend.async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title="Grzewca Zadupia",
        sidebar_icon="mdi:fire",
        frontend_url_path="grzewca-panel",
        config={
            "name": "grzewca-panel",
            "module_url": "/grzewca_zadupia/grzewca-panel.js",  # <--- module_url zamiast js_url
        },
    )

    return True

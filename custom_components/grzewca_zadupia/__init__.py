"""Integracja Grzewca Zadupia dla Home Assistant."""
import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv
from .const import DOMAIN
from .grzewca_manager import GrzewcaManager
from datetime import timedelta
from homeassistant.helpers import discovery
from homeassistant.helpers.event import async_track_state_change_event

_LOGGER = logging.getLogger(__name__)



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

NASTAWA_SCHEMA = vol.Schema(
    {
        vol.Required("norm"): vol.Coerce(float),
    },
    extra=vol.ALLOW_EXTRA,  # Zezwala na dodatkowe klucze (*low, *high itp.)
)

STREFA_SCHEMA = vol.Schema({
    vol.Required("nazwa"): cv.string,
    vol.Required("czujnik_temp"): cv.entity_id,
    vol.Required("nastawa_temp"): NASTAWA_SCHEMA,
})

CONFIG_SCHEMA = vol.Schema({
    DOMAIN: vol.Schema({
        vol.Required("piec_switch"): cv.entity_id,
        vol.Required("czas_trybu_pracy"): waliduj_czas_trybu_pracy,
        vol.Optional("histereza", default=0.2): vol.Coerce(float),
        vol.Required("strefy"): vol.All(cv.ensure_list, [STREFA_SCHEMA]),
    })
}, extra=vol.ALLOW_EXTRA)





async def async_setup(hass, config):
    """Inicjalizacja komponentu Grzewca Zadupia."""
    conf = config.get(DOMAIN)
    if conf is None:
        return True

    manager = GrzewcaManager(hass, conf)
    hass.data[DOMAIN] = manager

    # Domyślnie przypisujemy None dla encji wyboru trybu
    manager.tryb_select = None
    manager.czas_sensor = None

    # Zlecamy załadowanie platformy select (z pliku select.py)
    hass.async_create_task(
        discovery.async_load_platform(hass, "select", DOMAIN, {}, config)
    )
    # Podobnie sensor.
    hass.async_create_task(
        discovery.async_load_platform(hass, "sensor", DOMAIN, {}, config)
    )

    # Zbierzmy wszystkie encje do nasłuchiwania (czujniki i nastawy ze wszystkich stref)
    encji_do_nasluchu = []
    for strefa in conf["strefy"]:
        encji_do_nasluchu.append(strefa["czujnik_temp"])
        # encji_do_nasluchu.append(strefa["nastawa_temp"])

    async def _obsluz_zmiane_stanu(event):
        """Reakcja na zmianę dowolnej encji czujnika lub nastawy."""
        _LOGGER.debug("Zdarzenie zmiany stanu dla encji w Grzewcy: %s", event.data.get("entity_id"))
        await manager.async_aktualizuj_i_przelicz()

    # Rejestracja nasłuchiwacza zdarzeń w magistrali HA
    async_track_state_change_event(hass, encji_do_nasluchu, _obsluz_zmiane_stanu)

    # Pierwsze przeliczenie od razu przy starcie integracji
    await manager.async_aktualizuj_i_przelicz()

    # Rejestracja panelu administracyjnego (błąd panelu nie może wyłączyć sterowania grzaniem)
    try:
        from .admin_panel import async_setup_admin_panel

        await async_setup_admin_panel(hass, manager)
    except Exception as err:
        _LOGGER.exception("Nie udało się zarejestrować panelu administracyjnego Grzewcy: %s", err)

    _LOGGER.info(
        "🔥 Integracja Grzewca Zadupia została pomyślnie załadowana. Nasłuchiwanie na %d encjach.",
        len(encji_do_nasluchu)
    )
    return True

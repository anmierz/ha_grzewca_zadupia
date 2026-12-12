"""Integracja Grzewca Zadupia dla Home Assistant."""
import logging
import voluptuous as vol

import homeassistant.helpers.config_validation as cv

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
        vol.Required("strefy"): vol.All(cv.ensure_list, [STREFA_SCHEMA]),
    })
}, extra=vol.ALLOW_EXTRA)


async def async_setup(hass, config):
    """Inicjalizacja integracji z pliku configuration.yaml."""
    if DOMAIN not in config:
        return True

    conf = config[DOMAIN]
    piec_switch = conf["piec_switch"]
    strefy = conf["strefy"]

    _LOGGER.info("🔥 Integracja Grzewca Zadupia załadowana! Piec: %s, Liczba stref: %d", piec_switch, len(strefy))

    hass.data[DOMAIN] = {
        "piec_switch": piec_switch,
        "strefy": strefy,
    }

    return True

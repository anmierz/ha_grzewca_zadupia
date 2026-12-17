"""Platforma select dla integracji Grzewca Zadupia."""
from __future__ import annotations

import logging
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .const import DOMAIN
from .tryb_select import GrzewcaTrybSelect

_LOGGER = logging.getLogger(__name__)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Rejestracja encji select w Home Assistant przez mechanizm discovery."""
    if discovery_info is None:
        return

    # Pobieramy instancję managera zapisaną w hass.data
    manager = hass.data.get(DOMAIN)
    if not manager:
        _LOGGER.error("Nie znaleziono instancji GrzewcaManager w hass.data")
        return

    # Tworzymy encję wybieraka
    tryb_select = GrzewcaTrybSelect(manager)

    # Przypisujemy referencję do managera (na potrzeby późniejszej obsługi)
    manager.tryb_select = tryb_select

    # Wystawiamy encję do Home Assistanta
    async_add_entities([tryb_select])
    _LOGGER.info("Zarejestrowano encję trybu pracy ogrzewania (SelectEntity)")

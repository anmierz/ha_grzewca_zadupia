"""Platforma sensor dla integracji Grzewca Zadupia."""
from __future__ import annotations

import logging
from datetime import datetime
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Rejestracja encji sensor w Home Assistant."""
    if discovery_info is None:
        return

    manager = hass.data.get(DOMAIN)
    if not manager:
        _LOGGER.error("Nie znaleziono instancji GrzewcaManager w hass.data")
        return

    czas_sensor = GrzewcaCzasDoAutomatuSensor(manager)
    manager.czas_sensor = czas_sensor

    async_add_entities([czas_sensor])
    _LOGGER.info("Zarejestrowano encję czas do automatu (SensorEntity TIMESTAMP)")


class GrzewcaCzasDoAutomatuSensor(SensorEntity):
    """Encja odliczająca czas do powrotu do trybu Automat."""

    _attr_has_entity_name = True
    _attr_name = "Czas do trybu Automat"
    _attr_unique_id = "grzewca_zadupia_czas_do_automatu"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:timer-sand"

    def __init__(self, manager):
        self._manager = manager
        self._attr_native_value: datetime | None = None

    def ustaw_czas_docelowy(self, czas_docelowy: datetime | None) -> None:
        """Ustawia czas docelowy (datetime w UTC) lub None."""
        self._attr_native_value = czas_docelowy
        if self.hass:
            self.async_write_ha_state()  # Direct async update stanu w HA

"""Panel administracyjny dla integracji Grzewca Zadupia (gałąź koder_panel)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from urllib.parse import quote

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.panel_custom import async_register_panel

from .const import DOMAIN, OPCJE_TRYBU

_LOGGER = logging.getLogger(__name__)

PANEL_URL_PATH = "grzewca-admin"
PANEL_COMPONENT_NAME = "grzewca-admin-panel"
PANEL_SIDEBAR_TITLE = "Grzewca Admin"
PANEL_SIDEBAR_ICON = "mdi:fire"
STATIC_URL_PATH = "/grzewca_zadupia/static"
WS_CMD_ADMIN_INFO = f"{DOMAIN}/admin_info"


def wczytaj_manifest_wersje(component_dir: Path) -> str:
    """Odczytuje wersję z manifest.json (fallback 'unknown')."""
    manifest_path = component_dir / "manifest.json"
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return str(data.get("version", "unknown"))
    except (OSError, ValueError):
        return "unknown"


def wczytaj_build_info(component_dir: Path | None = None) -> dict:
    """Zwraca informacje o wersji z build_info.json lub fallback z manifestu."""
    comp_dir = Path(component_dir) if component_dir is not None else Path(__file__).resolve().parent
    manifest_version = wczytaj_manifest_wersje(comp_dir)

    fallback = {
        "version": manifest_version,
        "source": "manifest_fallback",
        "tag": None,
        "hash": None,
        "full_hash": None,
        "branch": None,
        "describe": None,
        "dirty": None,
        "build_time": None,
        "manifest_version": manifest_version,
    }

    build_file = comp_dir / "build_info.json"
    if not build_file.is_file():
        return fallback

    try:
        data = json.loads(build_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        _LOGGER.warning("Nie można odczytać %s: %s", build_file, err)
        return fallback

    if not isinstance(data, dict):
        return fallback

    wynik = {**fallback, **{k: v for k, v in data.items() if v is not None}}
    wynik["manifest_version"] = manifest_version
    if not wynik.get("version"):
        wynik["version"] = manifest_version
    return wynik


def _odczytaj_temp(czujnik_id: str, hass) -> float | None:
    """Cicho odczytuje temperaturę ze stanu HA (bez logowania błędów przy poll panelu)."""
    state = hass.states.get(czujnik_id)
    if state is None or state.state in ("unavailable", "unknown"):
        return None
    try:
        return float(state.state)
    except (ValueError, TypeError):
        return None


def pobierz_informacje_dla_panelu(
    hass,
    manager,
    component_dir: Path | None = None,
    *,
    wersja: dict | None = None,
) -> dict:
    """Składa pełny snapshot konfiguracji, stanu na żywo i wersji dla panelu admina."""
    if wersja is None:
        wersja = wczytaj_build_info(component_dir)
    sterownik = manager.sterownik_pieca

    tryb_raw = manager._czas_trybu_config
    czas_raw_serializable = (
        f"{tryb_raw.total_seconds():.0f}s" if hasattr(tryb_raw, "total_seconds") else tryb_raw
    )
    try:
        czas_sek = int(manager.pobierz_czas_trybu_pracy().total_seconds())
    except Exception:  # noqa: BLE001 - diagnostyka panelu nie może wywrócić odczytu
        czas_sek = None

    tryb_select_eid = None
    if manager.tryb_select is not None:
        tryb_select_eid = getattr(manager.tryb_select, "entity_id", None)
    czas_sensor_eid = None
    czas_docelowy_iso = None
    czas_docelowy_ts = None
    if manager.czas_sensor is not None:
        czas_sensor_eid = getattr(manager.czas_sensor, "entity_id", None)
        wartosc = getattr(manager.czas_sensor, "native_value", None)
        if isinstance(wartosc, datetime):
            czas_docelowy_iso = wartosc.isoformat()
            czas_docelowy_ts = int(wartosc.timestamp())

    piec_state = hass.states.get(manager.piec_switch)

    strefy_payload = []
    for strefa in manager.strefy:
        norm = strefa.nastawy.get("norm")
        strefy_payload.append(
            {
                "nazwa": strefa.nazwa,
                "czujnik_temp": strefa.czujnik_temp,
                "temp_aktualna": _odczytaj_temp(strefa.czujnik_temp, hass),
                "nastawy": dict(strefa.nastawy),
                "nastawa_norm": norm,
                "prog_on": round(norm - manager.histereza, 3) if norm is not None else None,
                "prog_off": round(norm + manager.histereza, 3) if norm is not None else None,
                "grzeje": bool(manager.stany_stref.get(strefa.nazwa, False)),
                "poziom": strefa.obecny_poziom,
            }
        )

    return {
        "wersja": wersja,
        "konfiguracja": {
            "piec_switch": manager.piec_switch,
            "histereza": manager.histereza,
            "czas_trybu_pracy_raw": czas_raw_serializable,
            "czas_trybu_pracy_sek": czas_sek,
            "min_czas_dzialania_pieca": sterownik.min_czas_dzialania,
            "min_czas_postoju_pieca": sterownik.min_czas_postoju,
            "strefy": [
                {
                    "nazwa": s.get("nazwa"),
                    "czujnik_temp": s.get("czujnik_temp"),
                    "nastawa_temp": dict(s.get("nastawa_temp") or {}),
                }
                for s in manager.strefy_config
            ],
        },
        "tryb": {
            "obecny": manager._obecny_tryb.value if hasattr(manager._obecny_tryb, "value") else str(manager._obecny_tryb),
            "opcje": [t.value for t in OPCJE_TRYBU],
            "czas_do_automatu_iso": czas_docelowy_iso,
            "czas_do_automatu_ts": czas_docelowy_ts,
            "timer_aktywny": manager._unsub_timer is not None,
        },
        "piec": {
            "entity_id": manager.piec_switch,
            "stan_ha": piec_state.state if piec_state is not None else None,
            "stan_aktualny_cache": sterownik._stan_aktualny,
            "docelowy_stan": sterownik._docelowy_stan,
            "blokada_czasowa": sterownik._blokada_czasowa,
            "min_czas_dzialania": sterownik.min_czas_dzialania,
            "min_czas_postoju": sterownik.min_czas_postoju,
        },
        "strefy": strefy_payload,
        "encje": {
            "tryb_select": tryb_select_eid,
            "czas_sensor": czas_sensor_eid,
            "piec_switch": manager.piec_switch,
        },
        "serwer": {
            "czas_odczytu": datetime.now(timezone.utc).isoformat(),
            "ha_version": getattr(getattr(hass, "config", None), "version", None),
            "location_name": getattr(getattr(hass, "config", None), "location_name", None),
        },
    }


def _stworz_handler_ws(wersja_info: dict):
    """Tworzy handler komendy WS z wersją zapamiętaną w pamięci (zero I/O na dysku w pętli zdarzeń)."""

    @websocket_api.websocket_command({vol.Required("type"): WS_CMD_ADMIN_INFO})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def _handle_admin_info(hass, connection, msg) -> None:
        """Zwraca dane administracyjne wyłącznie użytkownikom z uprawnieniami admin."""
        manager = hass.data.get(DOMAIN)
        if manager is None:
            connection.send_error(msg["id"], "not_found", "GrzewcaManager nie jest zainicjalizowany")
            return

        try:
            payload = pobierz_informacje_dla_panelu(hass, manager, wersja=wersja_info)
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Błąd składania danych dla panelu Grzewcy: %s", err)
            connection.send_error(msg["id"], "internal_error", str(err))
            return

        connection.send_result(msg["id"], payload)

    return _handle_admin_info


async def async_setup_admin_panel(hass, manager) -> None:
    """Rejestruje statyczny JS, komendę WebSocket i wpis panelu w sidebarze HA."""
    component_dir = Path(__file__).resolve().parent
    static_dir = component_dir / "static"

    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                url_path=STATIC_URL_PATH,
                path=str(static_dir),
                cache_headers=False,
            )
        ]
    )

    wersja_info = await hass.async_add_executor_job(wczytaj_build_info, component_dir)
    wersja = wersja_info.get("version", "0")
    module_url = f"{STATIC_URL_PATH}/panel.js?v={quote(str(wersja), safe='')}"

    websocket_api.async_register_command(hass, _stworz_handler_ws(wersja_info))

    await async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_COMPONENT_NAME,
        sidebar_title=PANEL_SIDEBAR_TITLE,
        sidebar_icon=PANEL_SIDEBAR_ICON,
        module_url=module_url,
        require_admin=True,
        config={
            "title": "Grzewca Zadupia — Panel administracyjny",
            "domain": DOMAIN,
        },
    )

    _LOGGER.info(
        "🔥 Panel administracyjny Grzewcy dostępny pod /%s (wersja %s)",
        PANEL_URL_PATH,
        wersja,
    )

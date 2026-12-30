"""Testy jednostkowe dla panelu administracyjnego Grzewcy (bez wymogu pytest-asyncio)."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

try:
    from custom_components.grzewca_zadupia.admin_panel import (
        pobierz_informacje_dla_panelu,
        wczytaj_build_info,
    )
    from custom_components.grzewca_zadupia.const import TrybOgrzewania
except ImportError:
    from grzewca_zadupia.admin_panel import (
        pobierz_informacje_dla_panelu,
        wczytaj_build_info,
    )
    from grzewca_zadupia.const import TrybOgrzewania


class TestBuildInfo(unittest.TestCase):
    def test_build_info_z_pliku(self):
        with tempfile.TemporaryDirectory() as tmp:
            comp = Path(tmp)
            (comp / "manifest.json").write_text('{"version": "0.2.5"}', encoding="utf-8")
            (comp / "build_info.json").write_text(
                json.dumps(
                    {
                        "version": "abc1234",
                        "tag": None,
                        "hash": "abc1234",
                        "branch": "koder_panel",
                    }
                ),
                encoding="utf-8",
            )
            info = wczytaj_build_info(comp)
            self.assertEqual(info["version"], "abc1234")
            self.assertEqual(info["hash"], "abc1234")
            self.assertEqual(info["branch"], "koder_panel")
            self.assertEqual(info["manifest_version"], "0.2.5")

    def test_build_info_z_tagiem(self):
        with tempfile.TemporaryDirectory() as tmp:
            comp = Path(tmp)
            (comp / "manifest.json").write_text('{"version": "0.2.5"}', encoding="utf-8")
            (comp / "build_info.json").write_text(
                json.dumps({"version": "v0.2.5", "tag": "v0.2.5"}), encoding="utf-8"
            )
            info = wczytaj_build_info(comp)
            self.assertEqual(info["version"], "v0.2.5")
            self.assertEqual(info["tag"], "v0.2.5")

    def test_build_info_brak_pliku_fallback_do_manifestu(self):
        with tempfile.TemporaryDirectory() as tmp:
            comp = Path(tmp)
            (comp / "manifest.json").write_text('{"version": "0.2.5"}', encoding="utf-8")
            info = wczytaj_build_info(comp)
            self.assertEqual(info["version"], "0.2.5")
            self.assertEqual(info["source"], "manifest_fallback")


class TestPayloadPanelu(unittest.TestCase):
    def _mock_hass_i_manager(self):
        stany = {
            "sensor.symulator_temp_salon": MagicMock(state="20.5"),
            "sensor.symulator_temp_sypialnia": MagicMock(state="unavailable"),
            "switch.symulator_piec": MagicMock(state="on"),
        }
        hass = MagicMock()
        hass.states.get.side_effect = lambda eid: stany.get(eid)
        hass.config.version = "2026.12.4"
        hass.config.location_name = "Zadupie"

        strefa = MagicMock()
        strefa.nazwa = "Salon"
        strefa.czujnik_temp = "sensor.symulator_temp_salon"
        strefa.nastawy = {"norm": 21.0, "low": 19.0}
        strefa.obecny_poziom = "norm"

        strefa2 = MagicMock()
        strefa2.nazwa = "Sypialnia"
        strefa2.czujnik_temp = "sensor.symulator_temp_sypialnia"
        strefa2.nastawy = {"norm": 20.0}
        strefa2.obecny_poziom = "norm"

        manager = MagicMock()
        manager.piec_switch = "switch.symulator_piec"
        manager.histereza = 0.2
        manager._czas_trybu_config = timedelta(minutes=30)
        manager.pobierz_czas_trybu_pracy.return_value = timedelta(minutes=30)
        manager.sterownik_pieca.min_czas_dzialania = 180
        manager.sterownik_pieca.min_czas_postoju = 180
        manager.sterownik_pieca._stan_aktualny = True
        manager.sterownik_pieca._docelowy_stan = True
        manager.sterownik_pieca._blokada_czasowa = False
        manager._obecny_tryb = TrybOgrzewania.WYMUSZONE
        manager.strefy = [strefa, strefa2]
        manager.stany_stref = {"Salon": True, "Sypialnia": False}
        manager.strefy_config = [
            {"nazwa": "Salon", "czujnik_temp": "sensor.symulator_temp_salon", "nastawa_temp": {"norm": 21.0, "low": 19.0}},
            {"nazwa": "Sypialnia", "czujnik_temp": "sensor.symulator_temp_sypialnia", "nastawa_temp": {"norm": 20.0}},
        ]
        manager.tryb_select.entity_id = "select.tryb_pracy_ogrzewania"
        manager.czas_sensor.entity_id = "sensor.czas_do_trybu_automat"
        manager.czas_sensor.native_value = datetime(2026, 12, 30, 13, 0, tzinfo=timezone.utc)
        return hass, manager

    def test_pobierz_informacje_dla_panelu_json_serializowalne(self):
        hass, manager = self._mock_hass_i_manager()
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "manifest.json").write_text('{"version": "0.2.5"}', encoding="utf-8")
            payload = pobierz_informacje_dla_panelu(hass, manager, tmp)

        json.dumps(payload)
        self.assertEqual(payload["tryb"]["obecny"], "Wymuszone grzanie")
        self.assertEqual(payload["konfiguracja"]["czas_trybu_pracy_sek"], 1800)
        self.assertTrue(payload["strefy"][0]["grzeje"])
        self.assertAlmostEqual(payload["strefy"][0]["prog_on"], 20.8)
        self.assertAlmostEqual(payload["strefy"][0]["prog_off"], 21.2)
        self.assertIsNone(payload["strefy"][1]["temp_aktualna"])
        self.assertFalse(payload["strefy"][1]["grzeje"])
        self.assertEqual(payload["encje"]["tryb_select"], "select.tryb_pracy_ogrzewania")
        self.assertIsNotNone(payload["tryb"]["czas_do_automatu_ts"])


if __name__ == "__main__":
    unittest.main()

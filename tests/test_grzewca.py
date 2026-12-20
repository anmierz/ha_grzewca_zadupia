import asyncio
import pytest
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from custom_components.grzewca_zadupia.grzewca_manager import GrzewcaManager, SterownikPieca

from custom_components.grzewca_zadupia import (
    CONFIG_SCHEMA,
    DOMAIN,
    async_setup,
)

class TestGrzewcaManager(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass = MagicMock()
        self.hass.services.async_call = AsyncMock()
        self.config = {
            "piec_switch": "switch.symulator_piec",
            "czas_trybu_pracy": 30,
            "histereza": 0.2,
            "strefy": [
                {
                    "nazwa": "Salon",
                    "czujnik_temp": "sensor.symulator_temp_salon",
                    "nastawa_temp": {
                        "norm": 20
                    }
                }
            ]
        }
        self.manager = GrzewcaManager(self.hass, self.config)

    def test_pobierz_wartosc_float_brak_encji(self):
        # Case 1: Encja nie istnieje w rejestrze (None)
        self.hass.states.get.return_value = None
        val = self.manager._pobierz_wartosc_float("sensor.literowka")
        self.assertIsNone(val)

    def test_pobierz_wartosc_float_unavailable(self):
        # Case 2a: Encja ma stan 'unavailable'
        mock_state = MagicMock()
        mock_state.state = "unavailable"
        self.hass.states.get.return_value = mock_state
        val = self.manager._pobierz_wartosc_float("sensor.symulator_temp_salon")
        self.assertIsNone(val)

    def test_pobierz_wartosc_float_unknown(self):
        # Case 2b: Encja ma stan 'unknown'
        mock_state = MagicMock()
        mock_state.state = "unknown"
        self.hass.states.get.return_value = mock_state
        val = self.manager._pobierz_wartosc_float("input_number.target_salon")
        self.assertIsNone(val)

    def test_pobierz_wartosc_float_bledny_string(self):
        # Case 3: Encja ma wartość tekstową nie będącą liczbą
        mock_state = MagicMock()
        mock_state.state = "invalid_number"
        self.hass.states.get.return_value = mock_state
        val = self.manager._pobierz_wartosc_float("sensor.symulator_temp_salon")
        self.assertIsNone(val)

    def test_pobierz_wartosc_float_poprawna_liczba(self):
        # Case 4: Poprawna konwersja float
        mock_state = MagicMock()
        mock_state.state = "21.5"
        self.hass.states.get.return_value = mock_state
        val = self.manager._pobierz_wartosc_float("sensor.symulator_temp_salon")
        self.assertEqual(val, 21.5)

    @pytest.mark.asyncio
    async def test_histereza_i_logika_or(self):
        # Test pełnego cyklu histerezy
        def mock_get(entity_id):
            m = MagicMock()
            if entity_id == "sensor.symulator_temp_salon":
                m.state = str(self.temp_salon)
            elif entity_id == "input_number.target_salon":
                m.state = "20.0"
            elif entity_id == "switch.symulator_piec":
                m.state = "off" if not self.piec_on else "on"
            return m

        self.hass.states.get.side_effect = mock_get
        self.piec_on = False

        self.hass.services.async_call = AsyncMock()

        with patch("custom_components.grzewca_zadupia.ster_piec.async_call_later"):
            # Temp 20.0 -> nie grzejemy
            self.temp_salon = 20.0
            await self.manager.async_aktualizuj_i_przelicz()
            self.assertFalse(self.manager.stany_stref["Salon"])

            # Spadek do 19.7 <= 19.8 -> Start grzania
            self.temp_salon = 19.7
            await self.manager.async_aktualizuj_i_przelicz()
            self.assertTrue(self.manager.stany_stref["Salon"])
            
            # Weryfikujemy czy wysłano komendę turn_on do pieca
            self.hass.services.async_call.assert_called_with(
                "switch", "turn_on", {"entity_id": "switch.symulator_piec"}, blocking=True
            )

    @pytest.mark.asyncio
    async def test_async_setup_rejestracja_nasluchiwania(self):
        """Test weryfikujący, czy przy inicjalizacji integracja rejestruje nasłuchiwanie zdarzeń."""
        mock_hass = MagicMock()
        mock_hass.services.async_call = AsyncMock()
        mock_hass.data = {}

        # ✅ Zamykamy przekazaną korutynę, żeby GC nie zgłaszał warningu o braku await
        mock_hass.async_create_task.side_effect = lambda coro: coro.close() if asyncio.iscoroutine(coro) else None

        config = {
            DOMAIN: {
                "piec_switch": "switch.symulator_piec",
                "czas_trybu_pracy": 30,
                "strefy": [
                    {
                        "nazwa": "Salon",
                        "czujnik_temp": "sensor.symulator_temp_salon",
                        "nastawa_temp": {"norm": 20},
                    }
                ],
            }
        }

        # Zaślepiamy discovery.async_load_platform, żeby test nie próbował ładować prawdziwego HA
        with patch(
            "homeassistant.helpers.discovery.async_load_platform",
            new_callable=AsyncMock,
        ) as mock_load:
            res = await async_setup(mock_hass, config)

            # 1. Sprawdzamy czy setup zwrócił True
            self.assertTrue(res)

            # 2. Sprawdzamy czy zarejestrowano nasłuchiwanie zdarzeń
            self.assertGreater(mock_hass.bus.async_listen.call_count, 0)

            # 3. (Opcjonalnie) Możemy sprawdzić, czy wywołano ładowanie 2 platform (select i sensor)
            self.assertEqual(mock_load.call_count, 2)


    @pytest.mark.asyncio
    async def test_zapobieganie_wyscigom_race_condition(self):
        """Test 4: Zapobieganie wielokrotnym wywołaniom serwisu przy szybkich zdarzeniach."""
        mock_hass = MagicMock()
        # ✅ Kluczowa poprawka: usługa w HA jest asynchroniczna, więc musi być AsyncMock
        mock_hass.services.async_call = AsyncMock()
        states_dict = {
            "switch.symulator_piec": Mock(state="off"),
            "sensor.temp_salon": Mock(state="19.0"),
            "input_number.target_salon": Mock(state="20.0"),
        }
        mock_hass.states.get.side_effect = lambda eid: states_dict.get(eid)

        conf = {
            "piec_switch": "switch.symulator_piec",
            "czas_trybu_pracy": 45,
            "hastereza": 0.2,
            "strefy": [
                {
                    "nazwa": "Salon",
                    "czujnik_temp": "sensor.temp_salon",
                    "nastawa_temp": {
                        "norm": 20
                    },
                }
            ],
        }

        manager = GrzewcaManager(mock_hass, conf)

        # 1. Pierwsze przeliczenie wysyła turn_on
        await manager.async_aktualizuj_i_przelicz()
        self.assertEqual(mock_hass.services.async_call.call_count, 1)

        # 2. Drugie natychmiastowe przeliczenie nie powiela wywołania serwisu turn_on
        await manager.async_aktualizuj_i_przelicz()
        self.assertEqual(mock_hass.services.async_call.call_count, 1)

    @pytest.mark.asyncio
    async def test_sterownik_pieca_ignorowanie_szpilki_podczas_postoju(self):
        """Test weryfikujący, czy szpilka temperatury w trakcie postoju zostanie zignorowana po wygaśnięciu timera."""
        mock_hass = MagicMock()
        mock_hass.services.async_call = AsyncMock()

        sterownik = SterownikPieca(
            mock_hass, "switch.piec", min_czas_dzialania=180, min_czas_postoju=180
        )

        # 1. Włączamy i natychmiast wyłączamy piec, aby wprowadzić go w stan postoju z blokadą
        await sterownik.async_ustaw_stan(True)
        # Udajemy wygaśnięcie timera pracy
        await sterownik._async_odblokuj_i_przelicz(None)
        await sterownik.async_ustaw_stan(False)

        # W tym momencie piec jest OFF i trwa blokada postoju. Resetujemy licznik wywołań mocka:
        mock_hass.services.async_call.reset_mock()

        # 2. Przychodzi szpilka (ON na 10 sekund, potem OFF) w trakcie trwania postoju:
        await sterownik.async_ustaw_stan(True)
        await sterownik.async_ustaw_stan(False)

        # W trakcie postoju nie powinno być żadnych wywołań switch.turn_on / turn_off:
        self.assertEqual(mock_hass.services.async_call.call_count, 0)

        # 3. Wybija timer postoju:
        await sterownik._async_odblokuj_i_przelicz(None)

        # 4. Weryfikujemy: Stan docelowy to False, więc piec NIE powtórzył włączenia!
        self.assertEqual(mock_hass.services.async_call.call_count, 0)
        self.assertFalse(sterownik._stan_aktualny)


if __name__ == "__main__":
    unittest.main()

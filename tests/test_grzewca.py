import unittest
from unittest.mock import MagicMock
from custom_components.grzewca_zadupia import GrzewcaManager

class TestGrzewcaManager(unittest.TestCase):
    def setUp(self):
        self.hass = MagicMock()
        self.config = {
            "piec_switch": "switch.symulator_piec",
            "histereza": 0.2,
            "strefy": [
                {
                    "nazwa": "Salon",
                    "czujnik_temp": "sensor.symulator_temp_salon",
                    "nastawa_temp": "input_number.target_salon"
                }
            ]
        }
        self.manager = GrzewcaManager(self.hass, self.config)

    def test_pobierz_wartosc_float_brak_encji(self):
        # Case 1: Encja nie istnieje w rejestrze (None)
        self.hass.states.get.return_value = None
        val = self.manager._pobierz_wartosc_float("sensor.brak")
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

    def test_histereza_i_logika_or(self):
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

        # Temp 20.0 (nastawa 20.0, histereza 0.2) -> dolny próg 19.8. Nie grzejemy.
        self.temp_salon = 20.0
        self.manager.aktualizuj_i_przelicz()
        self.assertFalse(self.manager.stany_stref["Salon"])

        # Spadek do 19.7 <= 19.8 -> Start grzania
        self.temp_salon = 19.7
        self.manager.aktualizuj_i_przelicz()
        self.assertTrue(self.manager.stany_stref["Salon"])

        # Wzrost do 20.1 (wewnątrz pętli histerezy < 20.2) -> Kontynuacja grzania
        self.temp_salon = 20.1
        self.manager.aktualizuj_i_przelicz()
        self.assertTrue(self.manager.stany_stref["Salon"])

        # Wzrost do 20.2 >= 20.2 -> Stop grzania
        self.temp_salon = 20.2
        self.manager.aktualizuj_i_przelicz()
        self.assertFalse(self.manager.stany_stref["Salon"])

if __name__ == "__main__":
    unittest.main()

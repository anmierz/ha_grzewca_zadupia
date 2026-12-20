import unittest
from custom_components.grzewca_zadupia.grzewca_manager import (
    waliduj_nastawy_strefy,
    GrzewcaStrefa,
)


class TestWalidacjaStrefy(unittest.TestCase):
    """Zestaw synchronicznych testów walidacji stref i ich nastaw."""

    def test_poprawne_nastawy(self):
        """Test poprawnego słownika z kompletem kluczy."""
        nastawy = {
            "norm": 21.5,
            "low": "20.0",
            "high": 22.5,
            "super_low": 17,
            "total_low": 16,
            "extremalnie_totalnie_low": 3,
        }
        res = waliduj_nastawy_strefy(nastawy, "Salon")
        self.assertEqual(res["norm"], 21.5)
        self.assertEqual(res["low"], 20.0)
        self.assertEqual(res["extremalnie_totalnie_low"], 3.0)

    def test_pusty_slownik_nastaw(self):
        """Brak jakichkolwiek nastaw powinien rzucić wyjątkiem o braku klucza 'norm'."""
        with self.assertRaises(ValueError) as ctx:
            waliduj_nastawy_strefy({}, "Salon")
        self.assertIn("nastawa_temp musi zawierać klucz 'norm'", str(ctx.exception))

    def test_brak_pozycji_norm(self):
        """Słownik bez klucza 'norm' powinien zostać odrzucony."""
        with self.assertRaises(ValueError) as ctx:
            waliduj_nastawy_strefy({"low": 19.0, "high": 22.0}, "Salon")
        self.assertIn("nastawa_temp musi zawierać klucz 'norm'", str(ctx.exception))

    def test_zly_klucz_nastawy(self):
        """Klucz nienależący do wzorca 'norm' / '*low' / '*high' (np. 'medium') wyrzuca błąd."""
        with self.assertRaises(ValueError) as ctx:
            waliduj_nastawy_strefy({"norm": 21.0, "medium": 19.0}, "Salon")
        self.assertIn("Nieprawidłowy klucz nastawy: 'medium'", str(ctx.exception))

    def test_wartosc_nienumeryczna(self):
        """Wartość, której nie da się przekonwertować na float, rzuca wyjątkiem."""
        with self.assertRaises(ValueError) as ctx:
            waliduj_nastawy_strefy({"norm": "dwadzieścia"}, "Salon")
        self.assertIn("Wartość nastawy 'norm'", str(ctx.exception))

    def test_nastawa_nie_jest_slownikiem(self):
        """Przekazanie liczby lub innego typu zamiast słownika wyrzuca błąd."""
        with self.assertRaises(ValueError) as ctx:
            waliduj_nastawy_strefy(21.5, "Salon")
        self.assertIn("'nastawa_temp' musi być słownikiem", str(ctx.exception))

    def test_strefa_klasa_pobieranie_temperatury(self):
        """Sprawdzamy pobieranie temperatury dla domyślnego oraz zmienionego poziomu."""
        strefa = GrzewcaStrefa("Salon", "sensor.temp_salon", {"norm": 21.5, "low": 19.0})
        
        # Domyślnie 'norm'
        self.assertEqual(strefa.pobierz_docelowa_temp(), 21.5)

        # Zmiana na 'low'
        strefa.obecny_poziom = "low"
        self.assertEqual(strefa.pobierz_docelowa_temp(), 19.0)

        # Zapytanie o nieistniejący poziom wraca bezpiecznie do 'norm'
        strefa.obecny_poziom = "nieistniejacy_poziom"
        self.assertEqual(strefa.pobierz_docelowa_temp(), 21.5)


if __name__ == "__main__":
    unittest.main()

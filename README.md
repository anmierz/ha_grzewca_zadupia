# 🔥 Grzewca Zadupia – Custom Component dla Home Assistant

Integracja sterująca ogrzewaniem w Home Assistant oparta o dynamiczną listę stref grzewczych.

## 🚀 Funkcje
* **Wielostrefowość (Opcja A)**: Dowolna liczba stref definiowana jawnie w `configuration.yaml`.
* **Symetryczna Histereza**: Domyślna wartość `0.2°C` (włączenie przy `nastawa - 0.2°C`, wyłączenie przy `nastawa + 0.2°C`).
* **Sterowanie Piecem (Logiczny OR)**: Piec pracuj dopóki przynajmniej jedna strefa wymaga dogrzania.
* **Integracja HACS**: Pełna obsługa instalacji i aktualizacji przez Marketplace.

## 📁 Struktura Repozytorium

```text
ha_grzewca_zadupia/
├── custom_components/
│   └── grzewca_zadupia/
│       ├── __init__.py        # Logika inicjalizacji i walidacji YAML
│       └── manifest.json      # Metadane HACS
├── tests/
│   └── test_grzewca.py        # Testy dymne (pytest)
├── .gitignore
├── hacs.json                  # Konfiguracja sklepu HACS
├── pytest.ini                 # Wyciszenie ostrzeżeń pytest
├── release.sh                 # Skrypt automatycznego podbijania wersji
└── README.md
```

## ⚙️ Przykładowa Konfiguracja w `configuration.yaml`

```yaml
grzewca_zadupia:
  piec_switch: switch.symulator_piec
  histereza: 0.2
  strefy:
    - nazwa: "Salon"
      czujnik_temp: sensor.symulator_temp_salon
      nastawa_temp: input_number.target_salon
    - nazwa: "Sypialnia"
      czujnik_temp: sensor.symulator_temp_sypialnia
      nastawa_temp: input_number.target_sypialnia
```

## 🧪 Testy Lokalne

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pytest homeassistant
pytest
```

## 🚀 Opublikowanie Nowej Wersji

```bash
chmod +x release.sh
./release.sh 0.1.0
```

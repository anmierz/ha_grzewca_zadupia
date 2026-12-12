# 🔥 Grzewca Zadupia – Custom Component dla Home Assistant

Integracja sterująca ogrzewaniem w Home Assistant oparta o dynamiczną listę stref grzewczych.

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
pip install pytest homeassistant voluptuous
pytest
```

## 🚀 Opublikowanie Nowej Wersji

```bash
chmod +x release.sh
./release.sh 0.1.0
```

from enum import StrEnum

DOMAIN = "grzewca_zadupia"

class TrybOgrzewania(StrEnum):
    AUTOMAT = "Automat"
    LATO = "Lato"
    WYMUSZONE = "Wymuszone grzanie"
    ZAWIESZONE = "Zawieszone grzanie"

OPCJE_TRYBU = [
    TrybOgrzewania.AUTOMAT,
    TrybOgrzewania.LATO,
    TrybOgrzewania.WYMUSZONE,
    TrybOgrzewania.ZAWIESZONE,
]

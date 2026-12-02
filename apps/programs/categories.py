"""Category defaults (SPEC §3). They only pre-fill the program; everything is editable."""

STAMP_ICONS = [
    ("coffee", "Café"),
    ("bread", "Pan"),
    ("plate", "Plato"),
    ("burger", "Hamburguesa"),
    ("pizza", "Pizza"),
    ("icecream", "Helado"),
    ("scissors", "Tijera"),
    ("flower", "Flor"),
    ("drop", "Gota"),
    ("dumbbell", "Pesa"),
    ("bag", "Bolsa"),
    ("perfume", "Perfume"),
    ("star", "Estrella"),
    ("heart", "Corazón"),
    ("check", "Check"),
    ("bone", "Hueso"),
    ("tooth", "Diente"),
    ("paw", "Huella"),
    ("shirt", "Camiseta"),
    ("polish", "Esmalte"),
    ("lipstick", "Labial"),
    ("beer", "Cerveza"),
    ("wine", "Copa"),
    ("cupcake", "Ponqué"),
    ("juice", "Jugo"),
    ("drumstick", "Pollo"),
    ("leaf", "Hoja"),
    ("wrench", "Llave"),
    ("pill", "Pastilla"),
]

CATEGORY_DEFAULTS = {
    "cafe": {"icon": "coffee", "goal": 8, "reward": "Un café gratis", "color": "#6B3E26"},
    "bakery": {"icon": "bread", "goal": 8, "reward": "Un pan dulce gratis", "color": "#C8792B"},
    "restaurant": {
        "icon": "plate",
        "goal": 10,
        "reward": "Un plato fuerte gratis",
        "color": "#9F2B2B",
    },
    "fastfood": {"icon": "burger", "goal": 8, "reward": "Un combo gratis", "color": "#E0531F"},
    "icecream": {"icon": "icecream", "goal": 8, "reward": "Un helado gratis", "color": "#E86A92"},
    "barber": {"icon": "scissors", "goal": 6, "reward": "Un corte gratis", "color": "#1F2A44"},
    "beauty": {"icon": "flower", "goal": 6, "reward": "Un servicio gratis", "color": "#B4558C"},
    "carwash": {"icon": "drop", "goal": 6, "reward": "Un lavado gratis", "color": "#1C6DD0"},
    "gym": {"icon": "dumbbell", "goal": 10, "reward": "Una clase gratis", "color": "#1E1E24"},
    "store": {"icon": "bag", "goal": 10, "reward": "10% de descuento", "color": "#2E7D5B"},
    "other": {"icon": "star", "goal": 8, "reward": "", "color": "#E2572B"},
}

PALETTE = [
    "#E2572B",
    "#C8792B",
    "#6B3E26",
    "#9F2B2B",
    "#E86A92",
    "#B4558C",
    "#6C4AB6",
    "#1F2A44",
    "#1C6DD0",
    "#0F8B8D",
    "#2E7D5B",
    "#1E1E24",
]


def defaults_for(category: str) -> dict:
    return CATEGORY_DEFAULTS.get(category, CATEGORY_DEFAULTS["other"])

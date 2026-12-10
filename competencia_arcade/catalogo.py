"""nombre, puntos por unidad y máximo de unidades válidas."""
JUEGOS = {
    "snake": ("Snake", 10, 10),
    "mahjong": ("Mahjong", 10, 3),
    "memoria": ("Memoria", 10, 3),
    "simon": ("Simón dice", 10, 8),
    "reflejos": ("Reflejos", 10, 3),
    "topo": ("Atrapa al topo", 2, 30),
    "tres-en-raya": ("Tres en raya", 10, 8),
    "luces": ("Apaga las luces", 10, 3),
    "puzzle": ("Rompecabezas", 10, 3),
    "pong": ("Pong de pared", 8, 12),
    "bloques": ("Bloques", 10, 10),
    "salto": ("Salta los obstáculos", 5, 20),
    "ultima-puerta": ("La Última Puerta", 25, 4),
}

JUEGOS_CLASICOS = tuple(slug for slug in JUEGOS if slug != "ultima-puerta")

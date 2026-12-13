from pathlib import Path

# Okno i zegar
WIDTH = 1280
HEIGHT = 720
FPS = 60
WINDOW_TITLE = "Traffic Simulation"

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "images"

# Kolory
COLOR_GRASS = (0, 110, 0)
COLOR_ROAD = (18, 18, 22)
COLOR_LINE = (240, 240, 240)
COLOR_CROSSWALK = (235, 235, 235)
COLOR_BTN_BG = (225, 232, 240)
COLOR_BTN_HOVER = (200, 215, 230)
COLOR_BTN_BORDER = (90, 105, 120)
COLOR_BTN_TEXT = (15, 20, 25)
COLOR_BTN_ACTIVE_START = (165, 230, 175)
COLOR_BTN_ACTIVE_STOP = (240, 175, 175)

# Geometria dróg (ruch prawostronny)
LANE_WIDTH = 70

# Jezdnia pozioma (4 pasy: 2 górne w lewo, 2 dolne w prawo)
H_ROAD_TOP = 220
H_ROAD_MID = 360
H_ROAD_BOTTOM = 500

# Współrzędne Y środków pasów poziomych
HORIZONTAL_LANES = {
    0: H_ROAD_TOP + LANE_WIDTH // 2,              # 255: górny zewnętrzny (zachód, dir = -1)
    1: H_ROAD_TOP + LANE_WIDTH + LANE_WIDTH // 2, # 325: górny wewnętrzny (zachód, dir = -1)
    2: H_ROAD_MID + LANE_WIDTH // 2,              # 395: dolny wewnętrzny (wschód, dir = +1)
    3: H_ROAD_MID + LANE_WIDTH + LANE_WIDTH // 2, # 465: dolny zewnętrzny (wschód, dir = +1)
}

# Jezdnia pionowa (2 pasy: lewy w dół, prawy w górę)
V_ROAD_LEFT = 420
V_ROAD_MID = 490
V_ROAD_RIGHT = 560

VERTICAL_LANES = {
    "south": V_ROAD_LEFT + LANE_WIDTH // 2,  # 455: ruch w dół
    "north": V_ROAD_MID + LANE_WIDTH // 2,   # 525: ruch w górę
}

# Główne przejście dla pieszych (prawa strona skrzyżowania)
CROSSWALK_X_START = 582
CROSSWALK_X_END = 630
CROSSWALK_CENTER_X = (CROSSWALK_X_START + CROSSWALK_X_END) // 2
CROSSWALK_STOP_WEST = CROSSWALK_X_END + 20    # 650: linia stopu górnej jezdni (przed zebrą)
CROSSWALK_STOP_EAST = CROSSWALK_X_START - 14  # 568: linia stopu dolnej jezdni przed zebrą (przy wył. światłach)

# Przejścia dla pieszych na bocznych ulicach (północ / południe)
NORTH_CROSSWALK_Y_START = 144
NORTH_CROSSWALK_Y_END = 190
NORTH_CROSSWALK_CENTER_Y = (NORTH_CROSSWALK_Y_START + NORTH_CROSSWALK_Y_END) // 2

SOUTH_CROSSWALK_Y_START = 530
SOUTH_CROSSWALK_Y_END = 576
SOUTH_CROSSWALK_CENTER_Y = (SOUTH_CROSSWALK_Y_START + SOUTH_CROSSWALK_Y_END) // 2

# Linie zatrzymania przed skrzyżowaniem (sygnalizacja świetlna)
INTERSECTION_STOP_WEST = CROSSWALK_STOP_WEST            # 650: wspólna linia przed prawą zebrą
INTERSECTION_STOP_EAST = V_ROAD_LEFT - 20               # 400: linia przed skrzyżowaniem dla dolnej jezdni
INTERSECTION_STOP_NORTH = NORTH_CROSSWALK_Y_START - 14  # 130: wlot z północy (przed północną zebrą)
INTERSECTION_STOP_SOUTH = SOUTH_CROSSWALK_Y_END + 14    # 590: wlot z południa (przed południową zebrą)

# Parametry pojazdów (prędkości w px/s)
VEHICLE_SPECS = {
    "slow": {
        "label": "Semi",
        "length": 92,
        "width": 34,
        "max_speed": 115.0,
        "accel": 75.0,
        "decel": 210.0,
        "color": (235, 235, 240),
        "accent": (70, 85, 110),
        "sprite_file": "vehicles/semi.png",
    },
    "average": {
        "label": "SUV",
        "length": 60,
        "width": 30,
        "max_speed": 175.0,
        "accel": 120.0,
        "decel": 270.0,
        "color": (200, 40, 45),
        "accent": (45, 50, 58),
        "sprite_file": "vehicles/suv.png",
    },
    "fast": {
        "label": "Sport",
        "length": 56,
        "width": 28,
        "max_speed": 245.0,
        "accel": 180.0,
        "decel": 340.0,
        "color": (45, 50, 58),
        "accent": (235, 180, 35),
        "sprite_file": "vehicles/sport.png",
    },
}

PEDESTRIAN_SPEED = 55.0
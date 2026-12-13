from collections import deque
import random
from src.config import (
    WIDTH,
    HEIGHT,
    H_ROAD_TOP,
    H_ROAD_BOTTOM,
    V_ROAD_LEFT,
    V_ROAD_RIGHT,
    CROSSWALK_CENTER_X,
    NORTH_CROSSWALK_CENTER_Y,
    SOUTH_CROSSWALK_CENTER_Y,
)

# Środki pasów chodników (szerokość chodnika = 24 px -> środek 12 px od krawężnika)
Y_TOP_SW = float(H_ROAD_TOP - 12)     # 208
Y_BOT_SW = float(H_ROAD_BOTTOM + 12)  # 512
X_LEFT_SW = float(V_ROAD_LEFT - 12)   # 408
X_RIGHT_SW = float(V_ROAD_RIGHT + 12) # 572

NODES: dict[str, tuple[float, float]] = {
    # Wejścia / wyjścia poza krawędziami mapy
    "EXIT_W_TOP": (-24.0, Y_TOP_SW),
    "EXIT_W_BOT": (-24.0, Y_BOT_SW),
    "EXIT_E_TOP": (float(WIDTH) + 24.0, Y_TOP_SW),
    "EXIT_E_BOT": (float(WIDTH) + 24.0, Y_BOT_SW),
    "EXIT_N_LEFT": (X_LEFT_SW, -24.0),
    "EXIT_N_RIGHT": (X_RIGHT_SW, -24.0),
    "EXIT_S_LEFT": (X_LEFT_SW, float(HEIGHT) + 24.0),
    "EXIT_S_RIGHT": (X_RIGHT_SW, float(HEIGHT) + 24.0),
    # Węzły na skrzyżowaniu i przy wejściach na przejścia
    "C_NW": (X_LEFT_SW, Y_TOP_SW),
    "C_NE": (X_RIGHT_SW, Y_TOP_SW),
    "C_SW": (X_LEFT_SW, Y_BOT_SW),
    "C_SE": (X_RIGHT_SW, Y_BOT_SW),
    "NW_CW": (X_LEFT_SW, float(NORTH_CROSSWALK_CENTER_Y)),
    "NE_CW": (X_RIGHT_SW, float(NORTH_CROSSWALK_CENTER_Y)),
    "SW_CW": (X_LEFT_SW, float(SOUTH_CROSSWALK_CENTER_Y)),
    "SE_CW": (X_RIGHT_SW, float(SOUTH_CROSSWALK_CENTER_Y)),
    "MAIN_N": (float(CROSSWALK_CENTER_X), Y_TOP_SW),
    "MAIN_S": (float(CROSSWALK_CENTER_X), Y_BOT_SW),
}

EXIT_NODES: list[str] = [n for n in NODES if n.startswith("EXIT_")]

# Krawędzie dwukierunkowe: (węzeł_A, węzeł_B, typ_przejścia_lub_None)
_RAW_EDGES: list[tuple[str, str, str | None]] = [
    ("EXIT_W_TOP", "C_NW", None),
    ("C_NW", "NW_CW", None),
    ("NW_CW", "EXIT_N_LEFT", None),
    ("NW_CW", "NE_CW", "north"),
    ("NE_CW", "EXIT_N_RIGHT", None),
    ("NE_CW", "C_NE", None),
    ("C_NE", "MAIN_N", None),
    ("MAIN_N", "EXIT_E_TOP", None),
    ("MAIN_N", "MAIN_S", "main"),
    ("C_SE", "MAIN_S", None),
    ("MAIN_S", "EXIT_E_BOT", None),
    ("C_SE", "SE_CW", None),
    ("SE_CW", "EXIT_S_RIGHT", None),
    ("SW_CW", "SE_CW", "south"),
    ("C_SW", "SW_CW", None),
    ("SW_CW", "EXIT_S_LEFT", None),
    ("EXIT_W_BOT", "C_SW", None),
]

ADJACENCY: dict[str, list[str]] = {n: [] for n in NODES}
EDGE_CROSSWALK: dict[tuple[str, str], str | None] = {}

for _a, _b, _cw in _RAW_EDGES:
    ADJACENCY[_a].append(_b)
    ADJACENCY[_b].append(_a)
    EDGE_CROSSWALK[(_a, _b)] = _cw
    EDGE_CROSSWALK[(_b, _a)] = _cw


def _shortest_path(start: str, goal: str) -> list[str]:
    queue: deque[list[str]] = deque([[start]])
    visited = {start}
    while queue:
        path = queue.popleft()
        cur = path[-1]
        if cur == goal:
            return path
        neighbors = list(ADJACENCY[cur])
        random.shuffle(neighbors)
        for nxt in neighbors:
            if nxt not in visited:
                visited.add(nxt)
                queue.append([*path, nxt])
    return [start, goal]


def _path_to_segments(node_path: list[str]) -> list[tuple[tuple[float, float], tuple[float, float], str | None]]:
    segments: list[tuple[tuple[float, float], tuple[float, float], str | None]] = []
    for i in range(len(node_path) - 1):
        u, v = node_path[i], node_path[i + 1]
        segments.append((NODES[u], NODES[v], EDGE_CROSSWALK[(u, v)]))
    return segments


def build_stroll_route() -> list[tuple[tuple[float, float], tuple[float, float], str | None]]:
    """Buduje losową trasę spacerową od jednej krawędzi ekranu do innej."""
    start = random.choice(EXIT_NODES)
    # Ok. 70% tras prowadzi przez co najmniej jedno przejście, ~30% to sam spacer po chodniku
    want_crosswalk = random.random() < 0.70

    candidates = [n for n in EXIT_NODES if n != start]
    random.shuffle(candidates)

    fallback_path: list[str] | None = None
    for goal in candidates:
        path = _shortest_path(start, goal)
        has_cw = any(EDGE_CROSSWALK[(path[i], path[i + 1])] is not None for i in range(len(path) - 1))
        if has_cw == want_crosswalk:
            return _path_to_segments(path)
        if fallback_path is None:
            fallback_path = path

    return _path_to_segments(fallback_path or [start, candidates[0]])


def build_crosswalk_route(crosswalk: str) -> list[tuple[tuple[float, float], tuple[float, float], str | None]]:
    """Buduje trasę startującą tuż przed wybranym przejściem, przechodzącą przez nie i odchodzącą chodnikiem."""
    if crosswalk == "main":
        if random.random() < 0.5:
            # Z północy na południe
            start_pos = (NODES["MAIN_N"][0] + random.choice((-28.0, 28.0)), Y_TOP_SW)
            exit_goal = random.choice(["EXIT_E_BOT", "EXIT_S_RIGHT", "EXIT_W_BOT"])
            tail = _shortest_path("MAIN_S", exit_goal)
            return [(start_pos, NODES["MAIN_N"], None), (NODES["MAIN_N"], NODES["MAIN_S"], "main"), *_path_to_segments(tail)]
        start_pos = (NODES["MAIN_S"][0] + random.choice((-28.0, 28.0)), Y_BOT_SW)
        exit_goal = random.choice(["EXIT_E_TOP", "EXIT_N_RIGHT", "EXIT_W_TOP"])
        tail = _shortest_path("MAIN_N", exit_goal)
        return [(start_pos, NODES["MAIN_S"], None), (NODES["MAIN_S"], NODES["MAIN_N"], "main"), *_path_to_segments(tail)]

    if crosswalk == "north":
        if random.random() < 0.5:
            start_pos = (X_LEFT_SW, NODES["NW_CW"][1] + random.choice((-28.0, 28.0)))
            exit_goal = random.choice(["EXIT_N_RIGHT", "EXIT_E_TOP"])
            tail = _shortest_path("NE_CW", exit_goal)
            return [(start_pos, NODES["NW_CW"], None), (NODES["NW_CW"], NODES["NE_CW"], "north"), *_path_to_segments(tail)]
        start_pos = (X_RIGHT_SW, NODES["NE_CW"][1] + random.choice((-28.0, 28.0)))
        exit_goal = random.choice(["EXIT_N_LEFT", "EXIT_W_TOP"])
        tail = _shortest_path("NW_CW", exit_goal)
        return [(start_pos, NODES["NE_CW"], None), (NODES["NE_CW"], NODES["NW_CW"], "north"), *_path_to_segments(tail)]

    # south
    if random.random() < 0.5:
        start_pos = (X_LEFT_SW, NODES["SW_CW"][1] + random.choice((-28.0, 28.0)))
        exit_goal = random.choice(["EXIT_S_RIGHT", "EXIT_E_BOT"])
        tail = _shortest_path("SE_CW", exit_goal)
        return [(start_pos, NODES["SW_CW"], None), (NODES["SW_CW"], NODES["SE_CW"], "south"), *_path_to_segments(tail)]
    start_pos = (X_RIGHT_SW, NODES["SE_CW"][1] + random.choice((-28.0, 28.0)))
    exit_goal = random.choice(["EXIT_S_LEFT", "EXIT_W_BOT"])
    tail = _shortest_path("SW_CW", exit_goal)
    return [(start_pos, NODES["SE_CW"], None), (NODES["SE_CW"], NODES["SW_CW"], "south"), *_path_to_segments(tail)]
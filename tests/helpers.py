"""Shared test helpers. Test code may use any Python feature (including
sorted()) — it acts as an independent check on the hand-written engine."""
from data.seed_network import COMPANIES, CONNECTIONS, PEOPLE
from engine.graph import Graph

YOU, ALI, TIM, BOB, FRED = 1, 2, 3, 4, 5
LEO = 24  # isolated on purpose


def seed_graph():
    return Graph.from_records(COMPANIES, PEOPLE, CONNECTIONS)


def is_valid_simple_route(graph, path, source, target):
    """True if path starts/ends correctly, uses real connections, and has no repeats."""
    if not path or path[0] != source or path[-1] != target:
        return False
    if len(set(path)) != len(path):
        return False
    for a, b in zip(path, path[1:]):
        if graph.strength(a, b) is None:
            return False
    return True

"""
The 500-PERSON DEMO NETWORK: the hand-made core plus 476 generated, fictional
people whose connections follow the patterns of a professional network.

  * teams: teammates know each other well            (strength 7-10)
  * companies: people elsewhere in the same company  (strength 4-6)
  * universities: alumni know each other loosely     (strength 3-5)
  * career moves: some keep a former colleague       (strength 3-6)
  * hubs: recruiters hold many weak connections      (strength 2-4)
  * managers and directors know a few more people

The seed is fixed, so everyone gets the same network. No real data is used.

WHY THE DEMO ANSWERS DON'T CHANGE. The core (seed_network.py) is kept as is,
and new people reach it ONLY through weak ties (strength 1-3, cost 8-10) to
GATEWAYS: core people who are at least 2 hops from You and are not needed by
any demo route. So a detour through new people
  * costs at least 8 to reach a gateway + 8 in + 8 out = 24, more than any of
    the top-5 routes to Tim (the dearest is 15);
  * from You to Tim takes at least 5 hops, beyond the 4-hop DFS limit;
  * never shortens anyone's BFS distance inside the core.
Leo Martin still has no connections. tests/test_network.py checks all of this.
"""
import random

from data.seed_network import COMPANIES as CORE_COMPANIES
from data.seed_network import CONNECTIONS as CORE_CONNECTIONS
from data.seed_network import PEOPLE as CORE_PEOPLE

TOTAL_PEOPLE = 500
SEED = 2026

NEW_COMPANIES = [
    (10, "Brightwave"), (11, "Quantica"), (12, "Northstar Labs"), (13, "Intel"),
    (14, "Adobe"), (15, "Salesforce"), (16, "Tesla"), (17, "Netflix"), (18, "Spotify"),
]
COMPANIES = CORE_COMPANIES + NEW_COMPANIES

# core ids that may receive weak ties from new people (see the docstring)
GATEWAYS = [8, 11, 12, 13, 14, 16, 17, 18, 19, 20, 21, 22, 23]

FIRST_NAMES = (
    "Adam Adriana Ahmed Aigerim Akira Alejandro Alice Amara Amit Ana Andre Anika Anton "
    "Arjun Asel Beatriz Bekzod Benjamin Bianca Brian Camila Carlos Chiara Chloe Claire "
    "Daniel Daria David Deepa Dilnoza Dmitri Elif Emily Emma Eric Fatima Felix Gabriel "
    "Hannah Haruto Hassan Helen Ibrahim Ines Irina Isaac Isabel Jacob James Javier "
    "Jessica Jin Joanna Jonas Julia Kamila Karim Katarina Kenji Kevin Laura Layla Lucas "
    "Lucia Madina Malik Marcus Maria Marta Mateo Maya Mehmet Mei Michael Miguel Nadia "
    "Natalia Nathan Nikolai Nisha Noah Nora Olivia Pablo Paolo Priya Rachel Rafael Rania "
    "Ravi Rebecca Ricardo Rohan Rustam Ryan Samira Samuel Sana Sebastian Selin Seo-yeon "
    "Sergei Sofia Sophie Stefan Tariq Thomas Valentina Victor Wei William Yasmin Yusuf Zara"
).split()
LAST_NAMES = (
    "Abdullaev Adeyemi Aguilar Ahmadi Alvarez Andersen Baker Banerjee Barros Bauer "
    "Bennett Bergman Brooks Carter Castillo Chavez Cohen Collins Cruz Dang Das Delgado "
    "Diaz Dubois Eriksson Ferrari Fischer Fofanah Foster Garcia Gomez Gonzalez Gupta "
    "Haddad Hansen Hayashi Hernandez Hoang Hoffmann Hughes Iqbal Ivanov Jansen Joshi "
    "Kamara Kang Karimov Keller Kovac Kowalski Kumar Larsson Laurent Li Lindqvist Lopes "
    "Mahmoud Malhotra Marino Martinez Mazur Mendoza Meyer Mishra Morales Moreno Mori "
    "Murphy Nair Nakamura Navarro Nguyen Nielsen Okeke Ortiz Parker Pereira Petrov "
    "Popescu Rahman Ramirez Reddy Reyes Ricci Romero Rosen Rustamov Sato Schmidt Sharma "
    "Shevchenko Silva Singh Sokolov Suleiman Sun Suzuki Tkachenko Torres Tran Turner "
    "Vargas Vasquez Verma Vogel Walker Weber Wojcik Wong Yamada Yildiz Yoshida Zaman Zhang"
).split()
UNIVERSITIES = 14
# (title, weight): repeated titles make a job search return many people
TITLES = [
    ("Software Engineer", 16), ("Senior Software Engineer", 9), ("Software Intern", 5),
    ("Backend Engineer", 7), ("Frontend Engineer", 6), ("Data Scientist", 7),
    ("Data Engineer", 5), ("ML Engineer", 6), ("AI Engineer", 4), ("AI Researcher", 3),
    ("Product Manager", 7), ("UX Designer", 5), ("DevOps Engineer", 5),
    ("Security Engineer", 4), ("Engineering Manager", 5), ("Director of Engineering", 2),
    ("Sales Lead", 4),
]


def _weighted_title(rng):
    total = 0
    for _, weight in TITLES:
        total += weight
    pick = rng.randrange(total)
    for title, weight in TITLES:
        pick -= weight
        if pick < 0:
            return title
    return TITLES[-1][0]


class _Edges:
    """Connections without duplicates or self-loops (the first one wins)."""

    def __init__(self, existing):
        self.seen = set()
        self.new = []
        for a, b, _ in existing:
            self.seen.add((a, b) if a < b else (b, a))

    def add(self, rng, a, b, lo, hi):
        key = (a, b) if a < b else (b, a)
        if a == b or key in self.seen:
            return
        self.seen.add(key)
        self.new.append((key[0], key[1], rng.randint(lo, hi)))


def build_network(total=TOTAL_PEOPLE, seed=SEED):
    """Return (companies, people, connections) in the seed_network.py format."""
    rng = random.Random(seed)
    used_names = {p[1] for p in CORE_PEOPLE}
    first_new = len(CORE_PEOPLE) + 1

    # ---- people, grouped into companies and teams -----------------------
    people, by_company, university, former = [], {}, {}, {}
    company_ids = [cid for cid, _ in COMPANIES]
    for pid in range(first_new, total + 1):
        while True:
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            if name not in used_names:
                break
        used_names.add(name)
        company = rng.choice(company_ids)
        people.append((pid, name, _weighted_title(rng), company))
        by_company.setdefault(company, []).append(pid)
        university[pid] = rng.randrange(UNIVERSITIES)
        if rng.random() < 0.3:
            former[pid] = rng.choice([c for c in company_ids if c != company])

    # one recruiter per company: its first new hire
    recruiters = [members[0] for members in by_company.values()]
    people = [(p, n, "Recruiter" if p in recruiters else t, c) for p, n, t, c in people]

    edges = _Edges(CORE_CONNECTIONS)
    earlier_companies = []
    for company, members in by_company.items():
        teams = []
        start = 0
        while start < len(members):
            size = rng.randint(4, 7)
            teams.append(members[start:start + size])
            start += size
        for t, team in enumerate(teams):
            for i, a in enumerate(team):
                if i:                                    # keeps each team connected
                    edges.add(rng, a, team[i - 1], 7, 10)
                for b in team[i + 1:]:
                    if rng.random() < 0.3:
                        edges.add(rng, a, b, 7, 10)
            if t:                                        # ... and the company connected
                edges.add(rng, rng.choice(team), rng.choice(teams[rng.randrange(t)]), 4, 6)
        if earlier_companies:                            # ... and the whole network
            other = by_company[rng.choice(earlier_companies)]
            edges.add(rng, rng.choice(members), rng.choice(other), 3, 5)
        earlier_companies.append(company)
        for a in members:
            if rng.random() < 0.35:
                edges.add(rng, a, rng.choice(members), 4, 6)

    # ---- the bridges between companies ----------------------------------
    alumni = {}
    for pid, school in university.items():
        alumni.setdefault(school, []).append(pid)
    for pid, _, title, _ in people:
        if rng.random() < 0.35:
            edges.add(rng, pid, rng.choice(alumni[university[pid]]), 3, 5)
        if pid in former and former[pid] in by_company:
            edges.add(rng, pid, rng.choice(by_company[former[pid]]), 3, 6)
        if title in ("Engineering Manager", "Director of Engineering"):
            for _ in range(3):
                edges.add(rng, pid, rng.randint(first_new, total), 3, 6)
    for recruiter in recruiters:
        for _ in range(12):
            edges.add(rng, recruiter, rng.randint(first_new, total), 2, 4)

    # ---- weak ties into the hand-made core -------------------------------
    core_company = {p[0]: p[3] for p in CORE_PEOPLE}
    for gateway in GATEWAYS:
        colleagues = by_company[core_company[gateway]]
        for _ in range(3):
            edges.add(rng, gateway, rng.choice(colleagues), 1, 3)

    return COMPANIES, CORE_PEOPLE + people, CORE_CONNECTIONS + edges.new

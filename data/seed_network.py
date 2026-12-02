"""
The SMALL SEEDED NETWORK — built by hand so every route has a known answer.

Why hand-made (not generated): with a small, fixed graph we can verify by eye
that BFS / Dijkstra / DFS return the correct routes. This same network is what
we show live in the demo. (Large RANDOM networks come later, in Phase 6, and are
used only for timing — never for checking correctness.)

Design goals baked in:
  * The PDF's page-1 example holds EXACTLY:
        - BFS shortest hops : You -> Ali -> Tim           (2 hops, cost 15)
        - Dijkstra cheapest : You -> Bob -> Fred -> Tim   (3 hops, cost  7)
      with cost(edge) = 11 - strength. (3,4) -> 8+7 = 15; (9,9,8) -> 2+2+3 = 7.
  * Target professional: Tim Park, AI Engineer @ Samsung (id 3).
  * Several companies + job titles so company/title search is meaningful.
  * Multiple routes to Tim so DFS / K-shortest can show real alternatives.
  * One person (Leo Martin, id 24) with NO connections -> demo Case 3:
      a profile that exists but has no reachable path.

ids are explicit and stable so the schema needs no AUTOINCREMENT (Postgres-ready).
"""

# --- companies: (id, name) -------------------------------------------------
COMPANIES = [
    (1, "Samsung"),
    (2, "Google"),
    (3, "Meta"),
    (4, "OpenAI"),
    (5, "Amazon"),
    (6, "Microsoft"),
    (7, "Apple"),
    (8, "Nexora"),      # a startup
    (9, "NVIDIA"),
]

# --- people: (id, name, title, company_id) ---------------------------------
# id 1 is the searching user: no title, no company.
PEOPLE = [
    (1,  "You",            None,                   None),
    (2,  "Ali Hassan",     "Software Engineer",    2),   # Google
    (3,  "Tim Park",       "AI Engineer",          1),   # Samsung  <-- target
    (4,  "Bob Chen",       "Product Manager",      3),   # Meta
    (5,  "Fred Owusu",     "ML Engineer",          1),   # Samsung
    (6,  "Sara Kim",       "Data Scientist",       2),   # Google
    (7,  "Nina Patel",     "AI Engineer",          4),   # OpenAI
    (8,  "Omar Farouk",    "Recruiter",            1),   # Samsung
    (9,  "Lena Weiss",     "Engineering Manager",  6),   # Microsoft
    (10, "Raj Mehta",      "Backend Engineer",     5),   # Amazon
    (11, "Mia Rossi",      "UX Designer",          7),   # Apple
    (12, "Diego Lopez",    "AI Researcher",        9),   # NVIDIA
    (13, "Yuki Tanaka",    "Data Engineer",        1),   # Samsung
    (14, "Grace Liu",      "CTO",                  8),   # Nexora
    (15, "Tom Becker",     "Frontend Engineer",    3),   # Meta
    (16, "Aisha Noor",     "ML Engineer",          4),   # OpenAI
    (17, "Peter Novak",    "DevOps Engineer",      5),   # Amazon
    (18, "Hana Cho",       "AI Engineer",          2),   # Google
    (19, "Marco Bianchi",  "Sales Lead",           6),   # Microsoft
    (20, "Elena Petrova",  "Research Scientist",   9),   # NVIDIA
    (21, "Sam Wright",     "Software Intern",      8),   # Nexora
    (22, "Kofi Mensah",    "Security Engineer",    7),   # Apple
    (23, "Ivy Zhang",      "AI Engineer",          1),   # Samsung
    (24, "Leo Martin",     "AI Engineer",          7),   # Apple -- isolated, no path
]

# --- connections: (person_1, person_2, strength 1..10) ---------------------
# Order within a pair does not matter here; the loader normalizes to a < b.
# strength 1 = weak acquaintance, 10 = very strong relationship.
CONNECTIONS = [
    # The page-1 example (do not change these five — the demo depends on them):
    (1, 2, 3),    # You  - Ali
    (2, 3, 4),    # Ali  - Tim
    (1, 4, 9),    # You  - Bob
    (4, 5, 9),    # Bob  - Fred
    (5, 3, 8),    # Fred - Tim

    # More of You's immediate network:
    (1, 6, 7),    # You  - Sara
    (1, 10, 5),   # You  - Raj
    (2, 6, 6),    # Ali  - Sara

    # Alternative routes toward Tim:
    (6, 7, 8),    # Sara - Nina
    (7, 3, 5),    # Nina - Tim
    (4, 9, 6),    # Bob  - Lena
    (9, 3, 3),    # Lena - Tim
    (5, 13, 7),   # Fred - Yuki
    (13, 3, 6),   # Yuki - Tim
    (8, 3, 9),    # Omar - Tim
    (6, 8, 4),    # Sara - Omar
    (23, 3, 7),   # Ivy  - Tim
    (23, 8, 8),   # Ivy  - Omar
    (13, 23, 5),  # Yuki - Ivy

    # Wider network (gives search results depth and more graph structure):
    (10, 17, 8),  # Raj   - Peter
    (17, 7, 5),   # Peter - Nina
    (11, 15, 7),  # Mia   - Tom
    (15, 4, 6),   # Tom   - Bob
    (12, 20, 9),  # Diego - Elena
    (20, 7, 6),   # Elena - Nina
    (16, 7, 7),   # Aisha - Nina
    (16, 18, 5),  # Aisha - Hana
    (18, 6, 6),   # Hana  - Sara
    (14, 21, 8),  # Grace - Sam
    (21, 10, 4),  # Sam   - Raj
    (14, 12, 5),  # Grace - Diego
    (19, 9, 7),   # Marco - Lena
    (22, 11, 6),  # Kofi  - Mia
    (12, 7, 4),   # Diego - Nina
    (22, 10, 5),  # Kofi  - Raj
    (19, 10, 3),  # Marco - Raj

    # (Leo Martin, id 24, intentionally has NO connections.)
]

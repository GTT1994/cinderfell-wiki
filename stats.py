"""Party stats from the damage table at the bottom of each session note."""
import re

NAMES = {"astor": "Astor Maren", "damakos": "Damakos", "damaoks": "Damakos",  # the template's spelling
         "elandir": "Elandir Greythorn", "jazz": "Jazz Quillspine",
         "lysander": "Lysander Felheart", "sloane": "Sloane Shellcross"}
PARTY = ["Astor Maren", "Damakos", "Elandir Greythorn", "Jazz Quillspine",
         "Lysander Felheart", "Sloane Shellcross"]
COLUMNS = {"damage dealt": "Dealt", "damage delt": "Dealt", "damage taken": "Taken",
           "hp healed": "Healed", "kills": "Kills", "friendly fire": "Friendly fire",
           "downed": "Downed", "1s rolled": "Nat 1s", "20s rolled": "Nat 20s"}
STATS = list(dict.fromkeys(COLUMNS.values()))
ROLLS = {"Nat 1s", "Nat 20s"}
FOUGHT = ("Dealt", "Taken", "Healed")


def parse(text):
    """-> (stats the table has, {character: {stat: number}}, problems). Blank cells are left out."""
    cols, data, problems = [], {}, []
    tables = 0
    for line in text.split("\n"):
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0].lower() == "name":
            tables += 1
            cols = [COLUMNS.get(c.lower()) for c in cells[1:]]
            problems += [f'unknown column "{c}"' for c, k in zip(cells[1:], cols) if not k]
            if len(set(cols)) != len(cols):
                problems.append("a column appears twice")
        elif cols and not re.fullmatch(r"[:\-\s]*", "".join(cells)):
            who = NAMES.get(cells[0].lower())
            if not who:
                problems.append(f'unknown name "{cells[0]}"')
                continue
            if who in data:
                problems.append(f"{who} has more than one row")
            row = data.setdefault(who, {})
            for stat, c in zip(cols, cells[1:]):
                if c and not c.isdigit():
                    problems.append(f'{who}, {stat}: "{c}" is not a whole number')
                elif c and stat:
                    row[stat] = int(c)
    if tables > 1:
        problems.append("more than one damage table")
    return [c for c in cols if c], data, problems


def page(sessions):
    """sessions: {number: note text} -> Markdown body"""
    logged = {}
    for n, text in sorted(sessions.items()):
        cols, data, problems = parse(text)
        for p in problems:
            print(f"Note: Session {n} damage table: {p}")
        if any(data.values()):
            logged[n] = (cols, data)

    def fought(row):
        return any(s in row for s in FOUGHT)

    def total(who, stat):
        return sum(d.get(w, {}).get(stat, 0) for w in who for _, d in logged.values())

    def count(who, stat):
        """How many sessions an average is taken over."""
        return sum(stat in cols and (stat in ROLLS or any(fought(d.get(w, {})) for w in who))
                   for cols, d in logged.values())

    def table(value):
        rows = ["| | " + " | ".join(STATS) + " |", "| --- |" + " ---: |" * len(STATS)]
        for label, who in [(f"[[{p}\\|{p.split()[0]}]]", [p]) for p in PARTY] + [("**Party**", PARTY)]:
            rows.append(f"| {label} | " + " | ".join(value(who, s) for s in STATS) + " |")
        return '<div class="stats">\n\n' + "\n".join(rows) + "\n\n</div>\n\n"

    def average(who, stat):
        n = count(who, stat)
        return f"{total(who, stat) / n:.1f}" if n else "–"

    fights = sum(any(fought(r) for r in d.values()) for _, d in logged.values())
    return (
        f"From the tables in {len(logged)} sessions, up to [[Session {max(logged)}]]. "
        f"{fights} of them recorded damage or healing. "
        "*Dealt* and *Taken* are damage; *Healed* is hit points healed.\n\n"
        "## Totals\n\n" + table(lambda w, s: f"{total(w, s):,}") +
        "## Averages per session\n\n" + table(average) +
        "## How these are worked out\n\n"
        "- **Combat averages** only count sessions where that character has damage or healing written down. "
        "The party row counts every session where anyone does.\n"
        "- **Natural 1s and 20s** are averaged over every session with a filled-in table that tracked rolls.\n"
        "- A blank counts as zero, so anything nobody wrote down is missing here. "
        "Session 1 didn't track healing, kills, rolls or downs, and downs start in Session 5.\n")

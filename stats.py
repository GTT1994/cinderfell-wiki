"""Party stats from the damage table at the bottom of each session note."""
import html, json, re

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
    """sessions: {number: note text} -> Markdown body. static/stats.js adds the filters and sorting,
    and works the numbers out the same way, so change both together."""
    logged = {}
    for n, text in sorted(sessions.items()):
        cols, data, problems = parse(text)
        for p in problems:
            print(f"Note: Session {n} damage table: {p}")
        if cols:
            logged[n] = (cols, data, any(r.get("Dealt") for r in data.values()))

    def counted(stat):
        """Rolls count in every session; everything else only where somebody dealt damage."""
        return [d for cols, d, fight in logged.values() if stat in cols and (fight or stat in ROLLS)]

    def total(who, stat):
        return sum(d.get(w, {}).get(stat, 0) for w in who for d in counted(stat))

    def table(value):
        rows = ["| | " + " | ".join(STATS) + " |", "| --- |" + " ---: |" * len(STATS)]
        for label, who in [(f"[[{p}\\|{p.split()[0]}]]", [p]) for p in PARTY] + [("**Party**", PARTY)]:
            rows.append(f"| {label} | " + " | ".join(value(who, s) for s in STATS) + " |")
        return "\n".join(rows)

    def average(who, stat):
        n = len(counted(stat))
        return f"{int(total(who, stat) / n * 10 + 0.5) / 10:.1f}" if n else "–"

    raw = [{"n": n, "fight": fight, "cols": [s in cols for s in STATS],
            "rows": {p.split()[0]: [d.get(p, {}).get(s, 0) for s in STATS] for p in PARTY}}
           for n, (cols, d, fight) in logged.items()]
    fights = sum(f for _, _, f in logged.values())
    return (
        f"From the tables in {len(logged)} sessions, up to [[Session {max(logged)}]]. "
        f"Somebody dealt damage in {fights} of them. "
        "*Dealt* and *Taken* are damage; *Healed* is hit points healed.\n\n"
        f'<div class="stats-controls" data-sessions="{html.escape(json.dumps(raw, separators=(",", ":")))}"></div>\n\n'
        '## Totals\n\n<div class="stats" data-kind="total">\n\n' + table(lambda w, s: f"{total(w, s):,}") +
        '\n\n</div>\n\n## Averages per session\n\n<div class="stats" data-kind="average">\n\n' + table(average) +
        "\n\n</div>\n\n## How these are worked out\n\n"
        "- **Everything except dice** only counts sessions where at least one person dealt damage, "
        "and is averaged over those sessions.\n"
        "- **Nat 1s and 20s** are counted and averaged over every session that tracked them.\n"
        "- A blank counts as zero, including when someone missed the session. "
        "Healing and kills start in Session 3, dice in Session 4 and downs in Session 5.\n")

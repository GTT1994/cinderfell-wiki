"""Turn the copied notes into easier-to-read pages. Called by sync.py; only ever touches content/.

- "Key: value" lines at the top of a note become a quick-facts box (blank ones are dropped)
- "[[Session 5]]" blocks become a collapsible History section
- session, NPC, quest and character section pages are generated from the notes
- the Party Stats page is worked out from the session damage tables (stats.py)
- the Day by Day note becomes a timeline that runs left to right
- the home page gets where the party ended up, the latest recap, active quests and section tiles
"""
import os, re

import stats

COLLAPSE_OVER = 3  # histories with more sessions than this start folded, except the newest

SESSION = re.compile(r"^\s*\[\[Session (\d+)\]\]\s*:?\s*$")
LABEL = re.compile(r"^\*{0,2}([A-Z][^:*\[\]|]{0,34}?)\s*(?:\*\*\s*:|:\*\*|:)\s*(.*?)\s*$")
RULE = re.compile(r"^\s*-{3,}\s*$")
IMAGE = re.compile(r"\s*(!\[\[[^\]|]+\.(?:png|jpe?g|webp|gif|avif|svg)(?:\|[^\]]*)?\]\])[ \t]*(?:\n|\Z)", re.I)
PROSE = {"Description", "Overview", "Notes", "Appearance"}  # never squeezed into the facts box


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def split_frontmatter(text):
    m = re.match(r"---\n(.*?\n)?---[ \t]*\n?", text, re.S)
    return (m.group(1) or "", text[m.end():]) if m else ("", text)


def join(front, body):
    return ("---\n" + front + "---\n" if front else "") + body.strip("\n") + "\n"


def width(line):
    return len(re.match(r"[ \t]*", line).group(0).expandtabs(4))


def tidy(lines):
    """Trim blank edges and shift the block left; "" if nothing but empty bullets remain."""
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    if not any(l.strip() not in ("", "-", "- [ ]") for l in lines):
        return ""
    base, out = width(lines[0]), []
    for l in lines:
        cols = max(width(l) - base, 0)
        out.append("\t" * (cols // 4) + " " * (cols % 4) + l.lstrip(" \t"))
    return "\n".join(out)


def parse(body, title):
    """-> (facts, blocks [(heading or None, text)], sessions [(number, text)])"""
    head, sessions, tail = [], [], []
    target = head
    for line in body.split("\n"):
        m = SESSION.match(line)
        if m:
            target = []
            sessions.append((int(m.group(1)), target))
        elif sessions and target is not tail and (RULE.match(line) or line.startswith("#")):
            target = tail
            target.append(line)
        else:
            target.append(line)

    facts, blocks, current, raw = [], [[None, []]], None, False
    for line in head:
        if re.match(r"^#\s", line) and line[1:].strip().lower() == title.lower():
            continue  # repeats the page title
        if line.startswith("#"):
            raw = True
        if raw:
            blocks[-1][1].append(line)
            continue
        if RULE.match(line):
            blocks.append([None, []])
            continue
        m = LABEL.match(line)
        if m:
            key, value = m.group(1).strip(), m.group(2)
            if not value or key in PROSE:
                blocks.append([key, [value] if value else []])
                continue
            if not any(h and tidy(b) for h, b in blocks):
                facts.append((key, value))
                continue
        blocks[-1][1].append(line)
    blocks = [(h, tidy(b)) for h, b in blocks]
    if tidy([l for l in tail if not RULE.match(l)]):
        blocks.append((None, tidy(tail)))
    return facts, [b for b in blocks if b[1]], [(n, tidy(t)) for n, t in sessions]


def life(facts, front):
    """The recorded status, or Dead where the note says so another way; else ""."""
    d = dict(facts)
    if d.get("Status"):
        return d["Status"]
    if re.search(r"^\s*-\s*Dead\s*$", front, re.M) or "Dead" in (d.get("Location"), d.get("Age")):
        return "Dead"
    return ""


def facts_box(facts):
    rows = [f'- <span class="k">{k}</span> <span class="v">{v}</span>' for k, v in facts]
    return '<div class="facts">\n\n' + "\n".join(rows) + "\n\n</div>\n\n" if rows else ""


def restructure(path, title, is_person, portrait=False):
    front, body = split_frontmatter(read(path))
    m = IMAGE.match(body)  # a picture on the first line
    picture = m.group(1) + "\n\n" if m else ""
    if m:
        body = body[m.end():]
    facts, blocks, sessions = parse(body, title)
    if is_person:
        status = life(facts, front)
        facts = [(k, v) for k, v in facts if k != "Status" and v != "Dead"]
        if status:
            facts.append(("Status", status))
    if picture and portrait:
        picture = f'<div class="portrait">\n\n{picture}</div>\n\n'
    out = picture + facts_box(facts)
    for heading, text in blocks:
        out += (f"## {heading[0] + heading[1:].lower() if heading.istitle() else heading}\n\n" if heading else "") + text + "\n\n"
    if sessions:
        out += "## History\n\n"
        newest = max(n for n, _ in sessions)
        for n, text in sessions:
            is_open = " open" if len(sessions) <= COLLAPSE_OVER or n == newest else ""
            out += (f'<details class="log"{is_open}>\n<summary>Session {n}</summary>\n\n{text}\n\n'
                    f"[[Session {n}|Full session notes]]\n\n</details>\n\n")
    if not out.strip():
        out = "*Nothing recorded here yet.*\n"
    write(path, join(front, out))
    return dict(facts)


def drop_blank_tables(body):
    """Remove damage tables nobody filled in."""
    def keep(m):
        rows = m.group(0).strip().split("\n")[2:]
        filled = any(c.strip() for r in rows for c in r.strip().strip("|").split("|")[1:])
        return m.group(0) if filled else ""
    return re.sub(r"(?:^\|.*(?:\n|\Z))+", keep, body, flags=re.M)


def session_page(path, n, numbers):
    """Label the recap and notes, add previous/next links. Returns the recap text."""
    front, body = split_frontmatter(read(path))
    body = drop_blank_tables(body).strip("\n")
    body = re.sub(r"^\*\*(Summary|Notes):\*\*\s*$", r"## \1\n", body, flags=re.M)
    recap = ""
    m = re.match(r"(?![-*#|\s])(.+?)\n+-{3,}[ \t]*\n(.*)", body, re.S)
    if m:
        recap = m.group(1).strip()
        body = f"## Recap\n\n{recap}\n\n## Notes\n\n{m.group(2).strip()}"
    i = numbers.index(n)
    links = [f"[[Session {numbers[i-1]}|← Session {numbers[i-1]}]]"] if i else []
    links.append("[[08. Sessions/index|All sessions]]")
    if i + 1 < len(numbers):
        links.append(f"[[Session {numbers[i+1]}|Session {numbers[i+1]} →]]")
    nav = '<div class="session-nav">\n\n' + " ".join(links) + "\n\n</div>\n\n"
    write(path, join(front, nav + body + "\n\n" + nav))
    return recap


def last_line(path):
    """The final bullet of a session's notes, which says where the party ended up."""
    bullets = re.findall(r"^[ \t]*[-*][ \t]+(\S.*?)[ \t]*$", read(path), re.M)
    return bullets[-1] if bullets else ""


def cell(text):
    return re.sub(r"(?<!\\)\|", r"\\|", text or "")


def link(rel, name):
    return f"[[{rel[:-3]}\\|{name}]]"


def table(headers, rows, cls):
    lines = ["| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return f'<div class="index-table {cls}">\n\n' + "\n".join(lines) + "\n\n</div>\n\n"


def section_page(dst, folder, title, body):
    heads = re.findall(r"^## (.+)$", body, re.M)
    if len(heads) > 1:
        body = ('<div class="pills jump">\n\n' + " ".join(f"[[#{h}|{h}]]" for h in heads)
                + "\n\n</div>\n\n" + body)
    write(os.path.join(dst, folder, "index.md"),
          f"---\ntitle: {title}\ncssclasses:\n  - custom-index\n---\n{body}")


def short_status(s):
    if not s:
        return ""
    word = "Dead" if re.match(r"(?i)(dead|deceased|died)", s) else re.split(r"[\s(,;]", s)[0]
    if "?" in s:
        word = word.rstrip("?") + "?"
    return f'<span class="status {re.sub("[^a-z]", "", word.lower())}">{word}</span>'


def chapters(dst):
    """Campaign Timeline entries -> [(first, last, title, text)]"""
    found = re.findall(r"^- \*\*Sessions? (\d+)(?:[–-](\d+))? — (.+?):\*\*\s*(.+)$",
                       read(os.path.join(dst, "14. Campaign Timeline.md")), re.M)
    return [(int(a), int(b or a), t, x) for a, b, t, x in found]


def timeline(path):
    """Day by Day note: "## Chapter" / "### Day 3 — Place" / bullets -> one list item per day.
    A "**Fight:**" bullet is highlighted; a closing [[Session N]] becomes a small link."""
    front, body = split_frontmatter(read(path))
    intro, *parts = re.split(r"^## (.+)$", body, flags=re.M)
    jumps, days = [], []
    for chapter, text in zip(parts[::2], parts[1::2]):
        _, *entries = re.split(r"^### (.+)$", text, flags=re.M)
        slug = "t-" + re.sub(r"[^a-z0-9]+", "-", chapter.lower()).strip("-")
        for i, (head, events) in enumerate(zip(entries[::2], entries[1::2])):
            when, _, place = head.partition(" — ")
            kind = "past" if not when.startswith("Day") else "gap" if when.startswith("Days") else "day"
            anchor = f' id="{slug}"' if i == 0 else ""
            days.append(f'- <span class="when {kind}"{anchor}>{when}</span> <span class="place">{place}</span>')
            for e in re.findall(r"^- (.+)$", events, re.M):
                e = re.sub(r"\s*\[\[(Session \d+)\]\]$", r' <span class="src">[[\1]]</span>', e)
                fight = e.startswith("**Fight:**")
                days.append("\t- " + (f'<span class="fight">{e[10:].strip()}</span>' if fight else e))
        if entries:
            jumps.append(f'<a href="#{slug}">{chapter}</a>')
    write(path, join(front, intro.strip() + '\n\n<div class="timeline-jump">' + " ".join(jumps)
                     + '</div>\n\n<p class="timeline-key"><span class="fight">Marks a fight</span></p>\n\n'
                     + '<div class="timeline" tabindex="0" role="region" aria-label="Timeline, scrolls sideways">\n\n'
                     + "\n".join(days) + "\n\n</div>\n"))


def first_sentences(text, limit=260):
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", text):
        if out and len(out) + len(s) > limit:
            break
        out += (" " if out else "") + s
    return out


def enhance(dst, home_template):
    # A folder with no notes in it (e.g. an unused quest folder) has nothing to show
    for root, dirs, files in os.walk(dst, topdown=False):
        if root != dst and not [d for d in os.listdir(root) if d != "index.md"]:
            for f in files:
                os.remove(os.path.join(root, f))
            os.rmdir(root)

    notes = {}
    for root, _, files in os.walk(dst):
        for name in sorted(files):
            rel = os.path.relpath(os.path.join(root, name), dst)
            if (not name.endswith(".md") or name == "index.md"
                    or rel.startswith(("08. Sessions", "14.", "16."))):
                continue
            title = re.sub(r"^\d+\.\s+", "", name[:-3])
            person = rel.startswith(("01.", "02."))
            notes[rel] = (title, restructure(os.path.join(root, name), title, person,
                                             portrait=person or rel.startswith("05.")))

    # Sessions, newest first, grouped by the chapters in the Campaign Timeline
    sdir = os.path.join(dst, "08. Sessions")
    numbers = sorted(int(m.group(1)) for f in os.listdir(sdir) if (m := re.match(r"Session (\d+)\.md$", f)))
    ended = last_line(os.path.join(sdir, f"Session {numbers[-1]}.md"))
    tables = {n: read(os.path.join(sdir, f"Session {n}.md")) for n in numbers}
    write(os.path.join(dst, "15. Party Stats.md"), "---\ntitle: Party Stats\n---\n" + stats.page(tables))
    recaps = {n: session_page(os.path.join(sdir, f"Session {n}.md"), n, numbers) for n in numbers}
    chaps = chapters(dst)
    covered = {n for a, b, _, _ in chaps for n in range(a, b + 1)}
    entries = [([n for n in numbers if a <= n <= b], t, x) for a, b, t, x in chaps]
    entries += [([n], f"Session {n}", first_sentences(recaps[n]) or "*No summary yet.*")
                for n in numbers if n not in covered]
    body = "New here? Start with [[Session 1]], or read the [[14. Campaign Timeline|timeline]] from the beginning.\n\n"
    for nums, t, x in sorted((e for e in entries if e[0]), key=lambda e: -e[0][0]):
        body += f"## {t}\n\n{x}\n\n" + '<div class="pills">\n\n'
        body += " ".join(f"[[Session {n}]]" for n in reversed(nums)) + "\n\n</div>\n\n"
    section_page(dst, "08. Sessions", "Sessions", body)

    timeline(os.path.join(dst, "16. Day by Day.md"))

    # NPCs by place, with role and status
    groups = {}
    for rel, (title, f) in notes.items():
        if rel.startswith("02. NPCs"):
            groups.setdefault(tuple(rel.split("/")[1:-1]), []).append((rel, title, f))
    body = ""
    shown = set()
    for key in sorted(groups, key=lambda k: (not k, k)):
        if key and key[0] not in shown:
            shown.add(key[0])
            body += f"## {key[0]}\n\n"
        if len(key) > 1:
            body += f"### {key[-1]}\n\n"
        if not key:
            continue
        rows = [[link(rel, t), cell(f.get("Occupation")), cell(f.get("Location")), short_status(f.get("Status"))]
                for rel, t, f in sorted(groups[key], key=lambda r: r[1])]
        body += table(["Name", "Role", "Location", "Status"], rows, "npcs")
    if () in groups:
        rows = [[link(rel, t), cell(f.get("Occupation")), cell(f.get("Location")), short_status(f.get("Status"))]
                for rel, t, f in groups[()]]
        body += "## Elsewhere\n\n" + table(["Name", "Role", "Location", "Status"], rows, "npcs")
    section_page(dst, "02. NPCs", "NPCs", body)

    # Main characters
    rows = [[link(rel, t), cell(f.get("Race")), cell(f.get("Class")), cell(f.get("Played By"))]
            for rel, (t, f) in notes.items() if rel.startswith("01.")]
    section_page(dst, "01. Main Characters", "Main Characters",
                 table(["Name", "Race", "Class", "Played by"], sorted(rows), "party"))

    # Quests, active first
    quests = [(rel, re.sub(r" Quest$", "", t), f) for rel, (t, f) in notes.items()
              if rel.startswith("07.") and f.get("Status")]
    quests.sort(key=lambda q: q[1])
    active = [q for q in quests if not q[2]["Status"].lower().startswith("complete")]
    done = [q for q in quests if q not in active]
    rows = lambda qs: [[link(r, t), cell(f.get("Goal")), cell(f.get("Quest Giver"))] for r, t, f in qs]
    body = "See also: [[07. Quests/01. Goals|the party's goals]] and [[07. Quests/02. Questions|open questions]].\n\n"
    body += f"## Active ({len(active)})\n\n" + table(["Quest", "Goal", "Given by"], rows(active), "quests")
    body += f"## Completed ({len(done)})\n\n" + table(["Quest", "Goal", "Given by"], rows(done), "quests")
    section_page(dst, "07. Quests", "Quests", body)

    # Home page
    latest = numbers[-1]
    recap = recaps[latest] or next((x for a, b, _, x in chaps if a <= latest <= b), "*No recap yet.*")
    where = f"**Where we ended up:** {ended}\n" if ended else ""
    pills = " ".join(f"[[{r[:-3]}|{t}]]" for r, t, _ in active)
    home = home_template
    for k, v in {"LATEST_SESSION": f"Session {latest}", "RECAP": recap, "WHERE": where, "ACTIVE_QUESTS": pills}.items():
        home = home.replace("{{" + k + "}}", v)
    write(os.path.join(dst, "index.md"), home)
    return latest

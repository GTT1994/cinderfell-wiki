"""Copy the player-safe part of the Obsidian vault into Quartz's content/ folder.

Run:  python3 -I sync.py
Never edits the vault; content/ is rebuilt from scratch every run.
"""
import os, re, shutil, sys, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from enhance import enhance

VAULT = os.path.expanduser(
    "~/Library/Mobile Documents/iCloud~md~obsidian/Documents/Champions of Cinderfell")
SRC = os.path.join(VAULT, "Champions of Cinderfell")
HERE = os.path.dirname(os.path.abspath(__file__))
DST = os.path.join(HERE, "content")

# Paths relative to SRC that never go on the site
EXCLUDE = {
    "08. Sessions/Izzy Session 8.md",  # personal notes; stay in the vault only
    "09. Recordings",
    "10. Templates",
    "12. Mysteries & Secrets.md",
    "13. Party Reference.md",
    "Champions of Cinderfell.md",  # empty home note; the landing page replaces it
}
# Folders whose pictures never go on the site, even if a published note shows one
PRIVATE = re.compile(r"DNU|To send to Sam|Recordings", re.I)
EMBED = re.compile(r"!\[\[([^\]|#]+?\.(?:png|jpe?g|webp|gif|avif|svg|heic))\s*(?:\\?\|[^\]]*)?\]\]", re.I)

NUMBERED = re.compile(r"^\d+\.\s+(.*)$")


def has_content(path):
    """False for untouched session templates (only "- " and an empty stats table)."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("|") and line not in ("-", "---"):
                return True
    return False


def fix_vault_paths(path):
    """[[Champions of Cinderfell/02. NPCs/X]] -> [[02. NPCs/X]] so links resolve on the site."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new = text.replace("[[Champions of Cinderfell/", "[[")
    if new != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)


LIST = re.compile(r"^([ \t]*)([-*+]|\d+\.)\s")


def width(ws):
    return len(ws.expandtabs(4))


def dedent_lists(path):
    """Obsidian shows tab-indented bullets under a line like [[Session 5]] as a list;
    standard Markdown treats them as plain text. Shift each such list left so it renders."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    out, base, prev = [], None, ""
    for line in lines:
        m = LIST.match(line)
        lead = re.match(r"^[ \t]*", line).group(0)
        if base is None and m and width(lead) > 0 and prev.strip() and not LIST.match(prev):
            base = width(lead)
        if base is not None:
            if not line.strip():
                base = None
            elif width(lead) >= base:
                cols = width(lead) - base
                line = "\t" * (cols // 4) + " " * (cols % 4) + line[len(lead):]
            else:
                base = None
        out.append(line)
        prev = line
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def copy_images():
    """Copy only the pictures that published notes show, wherever Obsidian saved them."""
    wanted = {}
    for root, _, files in os.walk(DST):
        for name in files:
            with open(os.path.join(root, name), encoding="utf-8") as f:
                for target in EMBED.findall(f.read()):
                    wanted.setdefault(nfc(target.split("/")[-1]), name)
    for root, dirs, files in os.walk(VAULT):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not PRIVATE.search(d)]
        for name in files:
            if nfc(name) in wanted:
                note = wanted.pop(nfc(name))
                inside = os.path.relpath(root, SRC)
                out = DST if inside.startswith("..") else os.path.join(DST, inside)
                os.makedirs(out, exist_ok=True)
                shutil.copy2(os.path.join(root, name), os.path.join(out, name))
                if name.lower().endswith(".heic"):
                    print(f"Note: {name} (in {note}) is HEIC, which most browsers can't show; save it as JPEG.")
    for name, note in wanted.items():
        print(f"Note: picture not found: {name} (in {note})")


def nfc(name):
    return unicodedata.normalize("NFC", name).lower()


def add_title(path, title):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1 and not re.search(r"^title:", text[4:end], re.M):
            text = "---\ntitle: " + title + "\n" + text[4:]
    else:
        text = "---\ntitle: " + title + "\n---\n" + text
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    os.makedirs(DST)

    for root, dirs, files in os.walk(SRC):
        rel_root = os.path.relpath(root, SRC)
        rel = lambda n: n if rel_root == "." else os.path.join(rel_root, n)
        dirs[:] = [d for d in dirs if not d.startswith(".") and rel(d) not in EXCLUDE
                   and not d.lower().endswith("images")]  # copy_images handles these
        out_dir = os.path.join(DST, rel_root)
        os.makedirs(out_dir, exist_ok=True)
        for name in files:
            if name.startswith(".") or not name.endswith(".md") or rel(name) in EXCLUDE:
                continue
            if rel_root == "08. Sessions" and not has_content(os.path.join(root, name)):
                continue
            out = os.path.join(out_dir, name)
            shutil.copy2(os.path.join(root, name), out)
            fix_vault_paths(out)
            dedent_lists(out)
            m = NUMBERED.match(name)
            if m:
                add_title(out, m.group(1)[:-3])
        # Numbered folders get a clean display name ("01. NPCs" -> "NPCs")
        m = NUMBERED.match(os.path.basename(root))
        if m and rel_root != "." and not os.path.exists(os.path.join(out_dir, "index.md")):
            with open(os.path.join(out_dir, "index.md"), "w", encoding="utf-8") as f:
                f.write("---\ntitle: " + m.group(1) + "\n---\n")

    copy_images()

    with open(os.path.join(HERE, "site", "index.md"), encoding="utf-8") as f:
        latest = enhance(DST, f.read())

    count = sum(len([n for n in fs if n.endswith(".md")]) for _, _, fs in os.walk(DST))
    print(f"Synced {count} pages into content/ (latest: Session {latest})")


if __name__ == "__main__":
    main()

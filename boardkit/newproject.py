"""Sets a project up for the board: list, settings, start file, the AI's commands. Never overwrites anything."""
import json
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
TEMPLATE = KIT / "boardkit" / "template"
AREAS = {"Funktionen": ("FUN", "✨", "205 75% 46%"), "Fehler": ("BUG", "🐞", "28 70% 48%"), "Oberfläche": ("UI", "🖥️", "265 50% 55%"),
         "Dokumente": ("DOC", "📄", "50 85% 40%"), "Tests und Werkzeuge": ("TST", "🧪", "215 8% 50%")}
MARK = "## Aufgabenboard (BoardKit)"


def fill(text, name, owner):
    for key, value in (("{kit}", (KIT / "board.py").as_posix()), ("{project}", name), ("{owner}", owner)):
        text = text.replace(key, value)
    return text


def free_port(root):
    taken = set()
    for f in root.parent.glob("*/board.json"):
        try:
            taken.add(json.loads(f.read_text(encoding="utf-8")).get("port", 8770))
        except (OSError, ValueError):
            pass
    return next(p for p in range(8770, 8870) if p not in taken)


def init(folder, name, owner, port=0):
    """returns what was written and what was left alone"""
    root = Path(folder).resolve()
    root.mkdir(parents=True, exist_ok=True)
    name = name or root.name
    wrote, kept = [], []

    def put(rel, text):
        file = root / rel
        if file.exists():
            return kept.append(rel)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode("utf-8"))
        wrote.append(rel)

    settings = dict(name=name, owner=owner, tasks="TASKS.md", archive="TASKS_DONE.md", inbox="Neu eingegangen",
                    port=port or free_port(root), max_begun=3, id_prefixes=["T"], categories={}, sections=[],
                    areas={k: dict(short=s, label=k, symbol=y, color=c) for k, (s, y, c) in AREAS.items()})
    put("board.json", json.dumps(settings, ensure_ascii=False, indent=2) + "\n")
    put("TASKS.md", f"# Aufgaben {name}\n\n## Neu eingegangen\n")
    bat = (TEMPLATE / "Board.bat").read_text(encoding="utf-8")
    put("Board.bat", bat.replace("{kit}", str(KIT / "board.py")).replace("{project}", name).replace("\n", "\r\n"))
    for skill in sorted((TEMPLATE / "skills").glob("*.md")):
        put(f".claude/skills/{skill.stem}/SKILL.md", fill(skill.read_text(encoding="utf-8"), name, owner))
    # these two belong to the project already, so they only get a few lines more
    for rel, mark, block in (("CLAUDE.md", MARK, fill((TEMPLATE / "CLAUDE.md").read_text(encoding="utf-8"), name, owner)),
                             (".gitignore", ".board/", ".board/\n")):
        file = root / rel
        old = file.read_bytes() if file.exists() else b""
        if mark.encode("utf-8") in old:
            kept.append(rel)
            continue
        end = b"\r\n" if b"\r\n" in old else b"\n"
        gap = b"" if not old else end if old.endswith(b"\n") else end * 2
        file.write_bytes(old + gap + block.encode("utf-8").replace(b"\n", end))
        wrote.append(rel)
    # an earlier board.json stays, so its port is the one that counts
    return root, json.loads((root / "board.json").read_text(encoding="utf-8")).get("port", 8770), wrote, kept

"""The board in the browser. Listens on this computer only and writes only the configured list."""
import hashlib
import json
import secrets
import threading
import urllib.request
import webbrowser
from urllib.parse import parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import VERSION
from .choose import Session, choose, words
from .tasks import Board, Clash, PRIORITIES, Refused, STATES, unclosed

WEB = Path(__file__).parent / "web"
FILES = {"/": ("index.html", "text/html"), "/board.js": ("board.js", "text/javascript"), "/board.css": ("board.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml")}


def state(board):
    stamp = board.stamp()  # before reading: a change in between is then noticed instead of missed
    cards = board.read()
    s = Session(board).read()
    best = choose(cards, s["mode"], s["taken"])
    keep = ("id", "text", "title", "section", "category", "priority", "status", "rank", "fields", "waits", "notes", "bad", "parent", "parts")
    return dict(stamp=stamp, name=board.set["name"], owner=board.owner, areas=board.areas, readonly=unclosed(board.lines()[0]), priorities=PRIORITIES, states=STATES,
                cards=[{k: c[k] for k in keep} | dict(line=c["line"] + 1, subs=[dict(text=x["text"], done=x["done"], id=x["id"]) for x in c["subs"]]) for c in cards],
                session=dict(task=s["task"], at=s["at"], active=s["active"], mode=words(s["mode"]), stamp=session_stamp(board)),
                next=dict(id=best["first"]["id"], title=best["first"]["title"], why=best["why"]) if best["first"] else None,
                faults=board.faults(cards))


def session_stamp(board):
    file = Session(board).file
    return str(file.stat().st_mtime_ns) if file.exists() else ""


def act(board, a):
    """one change; every value goes through the same checks as from the command line"""
    kind, name, OWNER = a.get("do"), a.get("id", ""), board.owner
    if kind == "set":
        return board.put(name, a["values"], OWNER, a.get("expect"))
    if kind == "move":
        return board.move(name, a["priority"], a.get("before"), OWNER, a.get("expect"))
    if kind == "undo":
        return board.undo(OWNER)
    if kind == "add":
        return board.add(a["text"], OWNER, a.get("values"), a.get("parent"))
    if kind == "text":
        return board.text(name, a["text"], a["expect"], OWNER)
    if kind == "note":
        return board.note(name, a["text"], OWNER)
    if kind == "tick":
        return board.tick(name, a["text"], bool(a["done"]), OWNER)
    if kind == "merge":
        return board.merge(name, a["into"], OWNER)
    if kind == "unmerge":
        return board.split_off(name, OWNER)
    if kind == "reopen":
        return board.reopen(name, a.get("why", ""), OWNER)
    if kind == "archive":
        return board.put_away(name, OWNER)
    if kind == "unarchive":
        return board.take_back(name, OWNER)
    raise Refused("Das kennt das Board nicht")


def handler(board, key, stop):
    class Handler(BaseHTTPRequestHandler):
        def say(self, code, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(data)

        def ours(self):
            """a foreign page may point its own name at this computer: only the plain address is answered"""
            port = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self.ours():
                return self.say(403, dict(error="fremde Adresse"))
            path = self.path.partition("?")[0]
            try:
                if path in FILES:
                    name, kind = FILES[path]
                    return self.say(200, (WEB / name).read_bytes().replace(b"%KEY%", key.encode()), kind)
                if path == "/api/who":
                    return self.say(200, dict(boardkit=VERSION, project=mark(board)))
                if path == "/api/stamp":
                    return self.say(200, dict(stamp=board.stamp(), session=session_stamp(board)))
                if path == "/api/state":
                    return self.say(200, state(board))
                if path == "/api/history":
                    one = parse_qs(self.path.partition("?")[2]).get("id", [""])[0]
                    return self.say(200, [e for e in board.history(0 if one else 150)[::-1] if not one or e.get("id") == one][:150])
                if path == "/api/archive":
                    cards = board.read(board.archive) if board.archive.exists() else []
                    return self.say(200, [dict(id=c["id"], text=c["text"], title=c["title"], category=c["category"], priority=c["priority"], status=c["status"], notes=c["notes"], subs=c["subs"], fields=c["fields"], rank=c["rank"], proof=c["fields"].get("Nachweis", "")) for c in cards])
                return self.say(404, dict(error="gibt es nicht"))
            except (OSError, UnicodeError, ValueError) as e:
                return self.say(500, dict(error=f"Die Aufgabenliste ist nicht lesbar: {e}"))

        def do_POST(self):
            port = self.server.server_address[1]
            if not self.ours() or self.headers.get("Origin") not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}") or self.headers.get("X-Board") != key:
                return self.say(403, dict(error="Die Anfrage kommt nicht vom Board"))
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 200_000:
                    return self.say(413, dict(error="zu groß"))
                a = json.loads(self.rfile.read(size))
                if self.path == "/api/stop":
                    self.say(200, dict(ok=True))
                    return stop()
                if self.path != "/api/do":
                    return self.say(404, dict(error="gibt es nicht"))
                act(board, a)
                return self.say(200, state(board))
            except Clash as e:
                return self.say(409, dict(error=str(e)))
            except Refused as e:
                return self.say(400, dict(error=str(e)))
            except (KeyError, TypeError, AttributeError, ValueError):
                return self.say(400, dict(error="Die Anfrage ist unvollständig"))
            except OSError as e:
                return self.say(500, dict(error=f"Nicht gespeichert: {e}"))

        def log_message(self, *a):
            pass
    return Handler


def mark(board):
    """tells one project from another without naming its path to whoever asks"""
    return hashlib.sha256(str(board.root).lower().encode("utf-8")).hexdigest()[:16]


def running(board, port):
    """whether this very project already has its board there"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/who", timeout=1) as r:
            return json.loads(r.read()).get("project") == mark(board)
    except (OSError, ValueError, AttributeError):
        return False


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows the other setting would let two servers share one port


def serve(project, browser=True, ready=None):
    board = Board(project)
    first, noted = board.set.get("port", 8770), board.own / "port"
    known = int(noted.read_text()) if noted.exists() and noted.read_text().isdigit() else first
    server = None
    # where it ran last comes first: another program may have held the usual number then
    for port in [known] + [p for p in range(first, first + 20) if p != known]:
        try:
            server = Server(("127.0.0.1", port), None)
            break
        except OSError:  # taken: by this board, or by somebody else's program, which is left alone
            if running(board, port):
                print(f"Das Board läuft schon: http://127.0.0.1:{port}")
                if browser:
                    webbrowser.open(f"http://127.0.0.1:{port}")
                return
    if server is None:
        raise Refused(f"Die Anschlüsse {first} bis {first + 19} sind alle belegt")
    noted.write_text(str(port))
    server.RequestHandlerClass = handler(board, secrets.token_hex(16), lambda: threading.Thread(target=server.shutdown).start())
    print(f"Board für {board.set['name']}: http://127.0.0.1:{port}\nListe: {board.file}\nBeenden: Knopf „Beenden“ im Board oder dieses Fenster schließen.", flush=True)
    if browser:
        webbrowser.open(f"http://127.0.0.1:{port}")
    if ready:
        ready(server)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

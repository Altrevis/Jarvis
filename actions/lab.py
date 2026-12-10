"""
lab — « Laboratoire »: environments of their own, to try code without touching
the computer it runs on.

    "Crée un labo Python avec pandas pour tester ce CSV"      create
    "Installe httpx dans le labo"                              install
    "Écris un script qui… et lance-le"                         write, run
    "Compare les deux versions"                                compare
    "Qu'est-ce qu'il y a dans mes labos ?"                     list, status

WHY
    Idea #15 of the user's list: Jarvis creates isolated environments to
    experiment — install dependencies, test code, run scripts, compare
    solutions — without touching the main system. The LABORATOIRE page of the
    window (LabPage in ui.py) designs one in a few clicks and is its bench;
    this tool lets Jarvis do the same by voice. Both share this module, so
    what one does, the other shows at once.

ISOLATION — three levels; the page offers the best one available first
    docker    A container (official image: python:3.12-slim, node:22-slim,
              debian:stable-slim). The lab's folder is the only thing of the
              computer it sees, at /lab; 1 GB of memory, 2 CPUs, 256
              processes, no capability, run as the user (the files stay
              theirs).
    sandbox   bubblewrap (Linux): the system read-only, the home folder and
              /run (the Docker socket, the session bus) hidden, a /tmp of
              its own. Uses the computer's python3 and node, nothing to
              download. No memory limit: the time limit stops a runaway.
    folder    A folder of its own: the packages go in the lab only (a venv,
              node_modules), the code runs as an ordinary program in the
              lab's folder and could read the user's files. The only level on
              Windows without Docker; the page says so.
    The internet is there to install packages, and cut while a script runs
    unless the lab allows it (docker and sandbox; folder cannot cut it).

FILES — <Documents>/JARVIS/labs/<name>/
    lab.json            what the lab is (language, isolation, packages, limits)
    main.py, …          the scripts: the user's, or Jarvis's
    .venv/  node_modules/  package.json  .home/     made by the lab
    runs.jsonl          every run, install and comparison: when, what, the
                        exit code, how long, the end of the output
    A lab is deleted with its folder. Docker images stay (docker image rm).
"""
from __future__ import annotations

import json
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Callable

from core.user_dirs import jarvis_documents_dir

INSIDE = "/lab"              # the lab's folder, seen from a container
DEFAULT_TIMEOUT = 60         # seconds a run may take
MAX_TIMEOUT = 900
SETUP_TIMEOUT = 900          # an image pulled, packages installed
OUTPUT_KEEP = 200_000        # characters of a run's output kept in memory
OUTPUT_LOG = 4_000           # of which the end is written to runs.jsonl
MAX_COMPARE_RUNS = 10
_RECORD_FILES = {"lab.json", "runs.jsonl", "package-lock.json"}
_ENV_DIRS = {".venv", "node_modules", ".home", "__pycache__"}

RUNTIMES = {
    "python": {"label": "Python", "image": "python:3.12-slim", "starter": "main.py",
               "suggest": ("requests", "httpx", "numpy", "pandas", "pytest", "rich",
                           "pydantic", "flask")},
    "node":   {"label": "Node.js", "image": "node:22-slim", "starter": "main.js",
               "suggest": ("axios", "lodash", "dayjs", "zod", "express", "chalk")},
    "shell":  {"label": "Shell", "image": "debian:stable-slim", "starter": "main.sh",
               "suggest": ()},
}
ISOLATIONS = {
    "docker":  {"label": "Conteneur Docker", "short": "DOCKER"},
    "sandbox": {"label": "Bac à sable", "short": "BAC À SABLE"},
    "folder":  {"label": "Dossier isolé", "short": "DOSSIER"},
}
_RUN_BY_SUFFIX = {".py": ["python"], ".js": ["node"], ".mjs": ["node"], ".cjs": ["node"],
                  ".sh": ["bash"]}
_STARTERS = {
    "python": ('"""Premier essai du labo « {name} »."""\n'
               "import platform\nimport sys\n\n"
               'print("Bonjour depuis le labo", "{name}")\n'
               'print("Python", sys.version.split()[0], "sur", platform.system())\n'),
    "node":   ('// Premier essai du labo « {name} ».\n'
               'console.log("Bonjour depuis le labo", "{name}");\n'
               'console.log("Node", process.version, "sur", process.platform);\n'),
    "shell":  ('#!/usr/bin/env bash\n# Premier essai du labo « {name} ».\n'
               'echo "Bonjour depuis le labo {name}"\nuname -sr\n'),
}
# What a package may look like: a name, extras, a version — never an option
# (a leading "-") or a path, since it goes to pip or npm as an argument.
_PACKAGE_RE = re.compile(r"^(@[a-z0-9][\w.\-]*/)?[A-Za-z0-9][\w.\-]*(\[[\w,.\-]+\])?"
                         r"([<>=!~^@][\w.*,<>=!~^@\-]*)?$")


class LabError(Exception):
    """What went wrong, in words the page can show and Jarvis can say."""


# ── The labs on disk ─────────────────────────────────────────────────────────

@dataclass
class Lab:
    path: Path
    name: str
    runtime: str = "python"
    isolation: str = "folder"
    packages: list[str] = field(default_factory=list)
    network: bool = False            # the internet while a script runs
    timeout: int = DEFAULT_TIMEOUT
    description: str = ""
    created: str = ""
    status: str = "setup"            # setup | ready | error
    error: str = ""

    @property
    def key(self) -> str:
        """What names the lab in events: its folder."""
        return self.path.name

    def root(self) -> str:
        """The lab's folder as the code inside sees it."""
        return INSIDE if self.isolation == "docker" else str(self.path)

    def save(self) -> None:
        data = {k: v for k, v in asdict(self).items() if k != "path"}
        tmp = self.path / "lab.json.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path / "lab.json")


def labs_dir() -> Path:
    return jarvis_documents_dir("labs")


def _load(folder: Path) -> Lab | None:
    try:
        data = json.loads((folder / "lab.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    known = {k: data[k] for k in Lab.__dataclass_fields__ if k in data and k != "path"}
    lab = Lab(path=folder, **{"name": folder.name, **known})
    if lab.runtime not in RUNTIMES:
        lab.runtime = "python"
    if lab.isolation not in ISOLATIONS:
        lab.isolation = "folder"
    return lab


def list_labs() -> list[Lab]:
    """Every lab, the one used last first."""
    labs = [lab for d in labs_dir().iterdir() if d.is_dir() and (lab := _load(d))]
    return sorted(labs, key=_last_used, reverse=True)


def _last_used(lab: Lab) -> float:
    return max((p.stat().st_mtime for p in (lab.path / "lab.json", lab.path / "runs.jsonl")
                if p.exists()), default=0.0)


def _fold(text: str) -> str:
    import unicodedata
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def get(name: str = "") -> Lab:
    """The lab called `name` (accents, case and a missing word forgiven), or
    the one used last when `name` is empty."""
    labs = list_labs()
    if not labs:
        raise LabError("Il n'y a encore aucun labo.")
    if not (name or "").strip():
        return labs[0]
    want = _fold(name)
    for test in (lambda f: f == want, lambda f: f.startswith(want), lambda f: want in f,
                 lambda f: all(w in f for w in want.split())):
        found = [lab for lab in labs if test(_fold(lab.name)) or test(_fold(lab.key))]
        if found:
            return found[0]
    raise LabError(f"Aucun labo « {name} ». Labos : " + ", ".join(lab.name for lab in labs))


def stamp() -> tuple:
    """Changes when a lab is made, changed, deleted or run: the page reads
    the labs again when it does."""
    out = []
    for d in sorted(labs_dir().iterdir()):
        for f in (d / "lab.json", d / "runs.jsonl"):
            try:
                out.append((str(f), f.stat().st_mtime_ns))
            except OSError:
                pass
    return tuple(out)


# ── What the computer offers ─────────────────────────────────────────────────

_avail: dict[str, tuple[bool, str]] = {}
_avail_at = 0.0
_avail_lock = threading.Lock()


def isolations(refresh: bool = False) -> dict[str, tuple[bool, str]]:
    """Each level: can it be used here, and why not. Docker is asked (up to
    six seconds) — call it off the interface's thread; the answer is kept a
    minute."""
    global _avail, _avail_at
    with _avail_lock:
        if _avail and not refresh and time.monotonic() - _avail_at < 60:
            return dict(_avail)
        found = {"docker": _docker_ok(), "sandbox": _sandbox_ok(),
                 "folder": (True, "Toujours possible")}
        _avail, _avail_at = found, time.monotonic()
        return dict(found)


def known_isolations() -> dict[str, tuple[bool, str]]:
    """The last answer of isolations(), without asking again (empty at first)."""
    with _avail_lock:
        return dict(_avail)


def best_isolation(found: dict[str, tuple[bool, str]] | None = None) -> str:
    found = found or isolations()
    return next(k for k in ("docker", "sandbox", "folder") if found.get(k, (False,))[0])


def _docker_ok() -> tuple[bool, str]:
    if not shutil.which("docker"):
        return False, "Docker n'est pas installé"
    try:
        r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                           capture_output=True, text=True, timeout=6)
    except subprocess.TimeoutExpired:
        return False, "Docker ne répond pas"
    except OSError as e:
        return False, f"Docker : {e}"
    if r.returncode != 0:
        if "permission denied" in (r.stderr or "").lower():
            return False, "Docker refuse l'accès (ajoute-toi au groupe docker)"
        return False, "Docker est installé mais pas démarré"
    return True, f"Docker {r.stdout.strip()}"


def _sandbox_ok() -> tuple[bool, str]:
    if platform.system() != "Linux":
        return False, "Linux seulement (bubblewrap)"
    if not shutil.which("bwrap"):
        return False, "bubblewrap n'est pas installé (sudo apt install bubblewrap)"
    try:
        r = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
                            "--unshare-all", "--die-with-parent", "true"],
                           capture_output=True, text=True, timeout=6)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"bubblewrap : {e}"
    if r.returncode != 0:
        return False, "bubblewrap est bloqué par le système (espaces de noms)"
    return True, "bubblewrap"


def _base_python() -> str:
    """The computer's Python, not Jarvis's venv: a lab's venv is made from it."""
    return getattr(sys, "_base_executable", "") or sys.executable


def _node_prefix() -> str:
    node = shutil.which("node")
    return str(Path(node).resolve().parent.parent) if node else ""


_versions: dict[str, str] = {}


def runtime_version(runtime: str, isolation: str) -> str:
    """'3.12', '22', 'bash'…: what the lab will run, for the page."""
    if isolation == "docker":
        tag = RUNTIMES[runtime]["image"].split(":")[1]
        return {"python": tag.split("-")[0], "node": tag.split("-")[0]}.get(runtime, "bash")
    if runtime == "python":
        return ".".join(platform.python_version_tuple()[:2])
    if runtime == "node":
        if "node" not in _versions:
            try:
                out = subprocess.run(["node", "--version"], capture_output=True, text=True,
                                     timeout=5).stdout.strip()
            except (OSError, subprocess.TimeoutExpired):
                out = ""
            _versions["node"] = out.lstrip("v").split(".")[0]
        return _versions["node"]
    return "bash"


def runtime_ok(runtime: str, isolation: str) -> tuple[bool, str]:
    """Can this language run at this level here (docker brings its own)."""
    if isolation == "docker" or runtime == "python":
        return True, ""
    if runtime == "node":
        return (True, "") if shutil.which("node") and shutil.which("npm") else \
            (False, "Node.js n'est pas installé sur cet ordinateur")
    return (True, "") if shutil.which("bash") else (False, "bash n'est pas disponible")


# ── Running something inside a lab ───────────────────────────────────────────

@dataclass
class _Job:
    label: str
    proc: subprocess.Popen | None = None
    container: str = ""
    stopped: bool = False


_busy: dict[str, _Job] = {}
_busy_lock = threading.Lock()
_listeners: list[Callable[[str, str, str], None]] = []


def subscribe(fn: Callable[[str, str, str], None]) -> None:
    """fn(lab key, kind, text), from any thread. kind: 'busy' (what started),
    'line' (a line of output), 'idle' (it ended: a one-line summary),
    'changed' (the lab or its files changed)."""
    if fn not in _listeners:
        _listeners.append(fn)


def unsubscribe(fn) -> None:
    if fn in _listeners:
        _listeners.remove(fn)


def _emit(lab: Lab, kind: str, text: str = "") -> None:
    for fn in list(_listeners):
        try:
            fn(lab.key, kind, text)
        except Exception:
            pass


def busy(lab: Lab) -> str:
    """What runs in the lab now, or ''."""
    with _busy_lock:
        job = _busy.get(lab.key)
        return job.label if job else ""


def _begin(lab: Lab, label: str) -> _Job:
    with _busy_lock:
        if lab.key in _busy:
            raise LabError(f"Le labo « {lab.name} » est occupé : {_busy[lab.key].label}.")
        job = _busy[lab.key] = _Job(label)
    _emit(lab, "busy", label)
    return job


def _end(lab: Lab, summary: str) -> None:
    with _busy_lock:
        _busy.pop(lab.key, None)
    _emit(lab, "idle", summary)


def stop(lab: Lab) -> bool:
    """Stop what runs in the lab (the STOP button)."""
    with _busy_lock:
        job = _busy.get(lab.key)
    if job is None:
        return False
    job.stopped = True
    _kill(job)
    return True


def _kill(job: _Job) -> None:
    if job.container:
        try:
            subprocess.run(["docker", "kill", job.container], capture_output=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            pass
    proc = job.proc
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    except OSError:
        proc.kill()


def _env(lab: Lab, root: str) -> dict[str, str]:
    """What the code inside finds in its environment."""
    host = lab.isolation == "folder"
    sep, bin_dir = (os.pathsep, "Scripts") if host and os.name == "nt" else (":", "bin")
    path = [f"{root}/.venv/{bin_dir}", f"{root}/node_modules/.bin"]
    if lab.isolation == "sandbox" and _node_prefix():
        path.append(f"{_node_prefix()}/bin")
    path += ([os.environ.get("PATH", "")] if host else
             ["/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin"])
    env = {"PATH": sep.join(path), "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONIOENCODING": "utf-8", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
           "PIP_NO_INPUT": "1", "npm_config_update_notifier": "false",
           "npm_config_fund": "false", "npm_config_audit": "false", "NO_COLOR": "1"}
    if (lab.path / ".venv").is_dir():
        env["VIRTUAL_ENV"] = f"{root}/.venv"
    if not host:
        env.update(HOME=f"{root}/.home", LANG="C.UTF-8", TERM="dumb")
    return env


def _command(lab: Lab, inner: list[str], network: bool, job: _Job,
             token: str) -> tuple[list[str], dict | None, str | None]:
    """argv, environment and working folder that run `inner` in the lab."""
    if lab.isolation == "docker":
        job.container = f"jarvis-lab-{uuid.uuid4().hex[:10]}"
        argv = ["docker", "run", "--rm", "--name", job.container,
                "--network", "bridge" if network else "none",
                "-v", f"{lab.path}:{INSIDE}", "-w", INSIDE,
                "--memory", "1g", "--cpus", "2", "--pids-limit", "256",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges"]
        if hasattr(os, "getuid"):
            argv += ["--user", f"{os.getuid()}:{os.getgid()}"]
        for k, v in _env(lab, INSIDE).items():
            argv += ["-e", f"{k}={v}"]
        # The time is taken inside: a container takes a second to start, and
        # that second would weigh on every comparison.
        timed = ['sh', '-c', 's=$(date +%s%N); "$@"; c=$?; e=$(date +%s%N); '
                 f'echo "@@LAB_{token} $c $((e-s))"; exit $c', "sh"]
        return argv + [RUNTIMES[lab.runtime]["image"]] + timed + inner, None, None
    if lab.isolation == "sandbox":
        hidden = [d for d in dict.fromkeys(("/tmp", "/run", "/home", str(Path.home()),
                                            "/media", "/mnt")) if os.path.isdir(d)]
        argv = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
        for d in hidden:
            argv += ["--tmpfs", d]
        resolve = "/run/systemd/resolve"           # /etc/resolv.conf points there
        if network and os.path.isdir(resolve):
            argv += ["--ro-bind", resolve, resolve]
        # Python and Node may live in the home folder (pyenv, nvm): shown again,
        # read-only.
        for prefix in {sys.base_prefix, _node_prefix()}:
            if prefix and any(prefix == d or prefix.startswith(d + "/") for d in hidden):
                argv += ["--ro-bind", prefix, prefix]
        argv += ["--bind", str(lab.path), str(lab.path), "--chdir", str(lab.path),
                 "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
        if network:
            argv.append("--share-net")
        for k, v in _env(lab, str(lab.path)).items():
            argv += ["--setenv", k, v]
        return argv + inner, None, None
    env = {**os.environ, **_env(lab, str(lab.path))}
    return inner, env, str(lab.path)


def _exec(lab: Lab, inner: list[str], job: _Job, *, network: bool, timeout: float,
          on_line: Callable[[str], None] | None = None) -> dict:
    """Run `inner` in the lab; every line of output goes to on_line and to
    the page as it comes. Returns exit, seconds, output, timed_out, stopped."""
    token = uuid.uuid4().hex[:12]
    argv, env, cwd = _command(lab, inner, network, job, token)
    marker = f"@@LAB_{token} "
    kw = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
              cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace", bufsize=1)
    if os.name == "posix":
        kw["start_new_session"] = True
    else:
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    started = time.monotonic()
    try:
        job.proc = subprocess.Popen(argv, **kw)
    except OSError as e:
        return {"exit": 127, "seconds": 0.0, "output": f"Impossible de lancer {inner[0]} : {e}\n",
                "timed_out": False, "stopped": False}
    chunks: list[str] = []
    kept = [0]
    inside: list[tuple[int, float]] = []

    def read() -> None:
        for line in job.proc.stdout:
            if line.startswith(marker):
                code, ns = line.split()[1:3]
                inside.append((int(code), int(ns) / 1e9))
                continue
            if kept[0] < OUTPUT_KEEP:
                chunks.append(line)
                kept[0] += len(line)
            text = line.rstrip("\n")
            if on_line:
                on_line(text)
            _emit(lab, "line", text)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    timed_out = False
    try:
        job.proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill(job)
        try:
            job.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            pass
    reader.join(timeout=5)
    seconds = time.monotonic() - started
    code = job.proc.returncode if job.proc.returncode is not None else -9
    if inside:
        code, seconds = inside[-1]
    if kept[0] >= OUTPUT_KEEP:
        chunks.append("\n[… sortie coupée : trop longue]\n")
    return {"exit": code, "seconds": round(seconds, 4), "output": "".join(chunks),
            "timed_out": timed_out, "stopped": job.stopped}


def _record(lab: Lab, rec: dict) -> dict:
    rec = {"at": datetime.now().isoformat(timespec="seconds"), **rec}
    if "output" in rec:
        rec["output"] = rec["output"][-OUTPUT_LOG:]
    with open(lab.path / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def history(lab: Lab, limit: int = 30) -> list[dict]:
    """The lab's last runs, installs and comparisons, newest first."""
    try:
        lines = (lab.path / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in reversed(lines[-limit:]):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


# ── Making a lab, and its packages ───────────────────────────────────────────

def _folder_name(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name)
    return re.sub(r"\s+", " ", clean).strip(" .")[:48]


def split_packages(text: str | list) -> list[str]:
    items = text if isinstance(text, list) else re.split(r"[\s,;]+", text or "")
    return [p.strip() for p in items if p and p.strip()]


def _check_packages(packages: list[str]) -> None:
    bad = [p for p in packages if not _PACKAGE_RE.match(p)]
    if bad:
        raise LabError("Nom de paquet refusé : " + ", ".join(bad)
                       + " (un nom, éventuellement une version : pandas, numpy==2.1, lodash@4)")


def package_base(spec: str, runtime: str) -> str:
    """'numpy' for 'numpy==2.1', '@types/node' for '@types/node@20'."""
    if runtime == "node":
        head, _, rest = spec.partition("/") if spec.startswith("@") else ("", "", spec)
        name = rest.split("@")[0]
        return f"{head}/{name}" if head else name
    return re.split(r"[\[<>=!~ ;]", spec)[0].lower()


def create(name: str, runtime: str = "python", isolation: str = "", packages=(),
           network: bool = False, timeout: int = DEFAULT_TIMEOUT,
           description: str = "") -> Lab:
    """The lab's folder, its lab.json and a first script, at once. Its
    environment is made by setup(), which takes longer: run it off the
    interface's thread."""
    if runtime not in RUNTIMES:
        raise LabError(f"Langage inconnu : {runtime} (python, node ou shell).")
    found = isolations()
    isolation = isolation or best_isolation(found)
    if isolation not in ISOLATIONS:
        raise LabError(f"Isolation inconnue : {isolation} (docker, sandbox ou folder).")
    ok, why = found[isolation]
    if not ok:
        raise LabError(f"{ISOLATIONS[isolation]['label']} indisponible : {why}.")
    ok, why = runtime_ok(runtime, isolation)
    if not ok:
        raise LabError(why + ".")
    packages = split_packages(packages) if runtime != "shell" else []
    _check_packages(packages)
    folder_name = _folder_name(name)
    if not folder_name:
        raise LabError("Donne un nom au labo.")
    folder = labs_dir() / folder_name
    if folder.exists():
        raise LabError(f"Un labo « {folder_name} » existe déjà.")
    folder.mkdir(parents=True)
    (folder / ".home").mkdir()
    lab = Lab(path=folder, name=name.strip(), runtime=runtime, isolation=isolation,
              packages=packages, network=bool(network),
              timeout=max(5, min(int(timeout or DEFAULT_TIMEOUT), MAX_TIMEOUT)),
              description=(description or "").strip(),
              created=datetime.now().isoformat(timespec="seconds"))
    starter = folder / RUNTIMES[runtime]["starter"]
    starter.write_text(_STARTERS[runtime].format(name=lab.name.replace('"', "'")),
                       encoding="utf-8")
    if runtime == "node":
        (folder / "package.json").write_text(json.dumps(
            {"name": "jarvis-lab", "version": "1.0.0", "private": True}, indent=2) + "\n",
            encoding="utf-8")
    lab.save()
    _emit(lab, "changed")
    return lab


def setup(lab: Lab, progress: Callable[[str], None] | None = None) -> Lab:
    """Make the lab's environment: its image (docker), its venv, its packages.
    Called after create() and by « Réinstaller »; blocks until done."""
    job = _begin(lab, "préparation")
    say = progress or (lambda _t: None)
    output: list[str] = []

    def line(text: str) -> None:
        output.append(text)

    started = time.monotonic()
    try:
        lab.status, lab.error = "setup", ""
        lab.save()
        if lab.isolation == "docker":
            _pull(lab, job, say)
        for d in (".venv", "node_modules"):
            shutil.rmtree(lab.path / d, ignore_errors=True)
        (lab.path / ".home").mkdir(exist_ok=True)
        if lab.runtime == "python":
            say("création de l'environnement Python")
            python = "python" if lab.isolation == "docker" else _base_python()
            r = _exec(lab, [python, "-m", "venv", f"{lab.root()}/.venv"], job,
                      network=False, timeout=SETUP_TIMEOUT, on_line=line)
            _check_step(r, job, "La création de l'environnement Python")
        if lab.packages:
            say("installation de " + ", ".join(lab.packages))
            r = _exec(lab, _install_cmd(lab, lab.packages), job, network=True,
                      timeout=SETUP_TIMEOUT, on_line=line)
            _check_step(r, job, "L'installation des paquets")
        lab.status = "ready"
    except LabError as e:
        lab.status, lab.error = "error", str(e)
    finally:
        lab.save()
        _record(lab, {"kind": "setup", "target": "préparation", "exit": 0 if lab.status == "ready" else 1,
                      "seconds": round(time.monotonic() - started, 2),
                      "packages": lab.packages, "output": "\n".join(output),
                      "error": lab.error})
        _end(lab, "Labo prêt" if lab.status == "ready" else f"Échec : {lab.error}")
    if lab.status == "error":
        raise LabError(lab.error)
    return lab


def _pull(lab: Lab, job: _Job, say: Callable[[str], None]) -> None:
    image = RUNTIMES[lab.runtime]["image"]
    if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0:
        return
    say(f"téléchargement de l'image {image} (une fois pour toutes)")
    _emit(lab, "line", f"docker pull {image}")
    proc = job.proc = subprocess.Popen(["docker", "pull", image], stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, errors="replace")
    for text in proc.stdout:
        _emit(lab, "line", text.rstrip("\n"))
    if proc.wait() != 0 or job.stopped:
        raise LabError(f"Docker n'a pas pu télécharger {image}"
                       + (" (arrêté)" if job.stopped else " — vérifie la connexion"))


def _check_step(r: dict, job: _Job, what: str) -> None:
    if job.stopped:
        raise LabError(f"{what} a été arrêtée.")
    if r["timed_out"]:
        raise LabError(f"{what} a pris plus de {SETUP_TIMEOUT // 60} minutes.")
    if r["exit"] != 0:
        tail = [l for l in r["output"].strip().splitlines() if l.strip()][-1:] or ["?"]
        raise LabError(f"{what} a échoué : {tail[0][:200]}")


def _install_cmd(lab: Lab, packages: list[str]) -> list[str]:
    if lab.runtime == "node":
        return ["npm", "install", "--no-audit", "--no-fund", *packages]
    return [f"{lab.root()}/.venv/bin/python" if not (lab.isolation == "folder" and os.name == "nt")
            else str(lab.path / ".venv" / "Scripts" / "python.exe"),
            "-m", "pip", "install", "--no-input", "--disable-pip-version-check", *packages]


def install(lab: Lab, packages, progress: Callable[[str], None] | None = None) -> Lab:
    """Add packages to the lab (the internet is open for it)."""
    packages = split_packages(packages)
    if lab.runtime == "shell":
        raise LabError("Un labo Shell n'a pas de paquets : choisis Python ou Node.js.")
    _check_packages(packages)
    if not packages:
        raise LabError("Quel paquet installer ?")
    if lab.status != "ready":
        raise LabError("Le labo n'est pas prêt : réinstalle-le d'abord.")
    job = _begin(lab, "installation de " + ", ".join(packages))
    if progress:
        progress("installation de " + ", ".join(packages))
    r = {"exit": 1, "seconds": 0.0, "output": ""}
    summary = "Installation interrompue"
    try:
        r = _exec(lab, _install_cmd(lab, packages), job, network=True, timeout=SETUP_TIMEOUT)
        _check_step(r, job, "L'installation")
        bases = {package_base(p, lab.runtime) for p in packages}
        lab.packages = [p for p in lab.packages if package_base(p, lab.runtime) not in bases]
        lab.packages += packages
        lab.save()
        summary = "Installé : " + ", ".join(packages)
    except LabError as e:
        summary = str(e)
        raise
    finally:
        _record(lab, {"kind": "install", "target": ", ".join(packages), "exit": r["exit"],
                      "seconds": r["seconds"], "output": r["output"]})
        _end(lab, summary)
    return lab


def uninstall(lab: Lab, package: str) -> Lab:
    """Take one package out of the lab."""
    base = package_base(package, lab.runtime)
    job = _begin(lab, f"désinstallation de {base}")
    try:
        cmd = (["npm", "uninstall", "--no-audit", "--no-fund", base] if lab.runtime == "node"
               else _install_cmd(lab, [])[:3] + ["uninstall", "-y", base])
        r = _exec(lab, cmd, job, network=False, timeout=SETUP_TIMEOUT)
        if r["exit"] != 0:
            raise LabError(f"{base} n'a pas pu être retiré.")
        lab.packages = [p for p in lab.packages if package_base(p, lab.runtime) != base]
        lab.save()
    finally:
        _end(lab, f"Retiré : {base}")
    return lab


def configure(lab: Lab, network: bool | None = None, timeout: int | None = None) -> Lab:
    if network is not None:
        lab.network = bool(network)
    if timeout is not None:
        lab.timeout = max(5, min(int(timeout), MAX_TIMEOUT))
    lab.save()
    _emit(lab, "changed")
    return lab


def delete(lab: Lab) -> None:
    """The lab and its folder, for good."""
    stop(lab)
    shutil.rmtree(lab.path)
    _emit(lab, "changed")


# ── Its files ────────────────────────────────────────────────────────────────

def files(lab: Lab) -> list[str]:
    """The lab's own files (not its environment), the starter first."""
    out = []
    for folder, dirs, names in os.walk(lab.path):
        # Pruned here: node_modules alone can hold thousands of files.
        dirs[:] = [d for d in dirs if d not in _ENV_DIRS and not d.startswith(".")]
        for n in names:
            rel = (Path(folder) / n).relative_to(lab.path).as_posix()
            if not n.startswith(".") and rel not in _RECORD_FILES:
                out.append(rel)
    starter = RUNTIMES[lab.runtime]["starter"]
    return sorted(out, key=lambda f: (f != starter, f.count("/"), f.lower()))


def _inside(lab: Lab, filename: str) -> Path:
    """A path in the lab, never out of it."""
    rel = (filename or "").strip().replace("\\", "/").lstrip("/")
    if not rel:
        raise LabError("Quel fichier ?")
    path = (lab.path / rel).resolve()
    if lab.path.resolve() not in path.parents:
        raise LabError("Ce fichier n'est pas dans le labo.")
    if any(part in _ENV_DIRS for part in Path(rel).parts) or rel in _RECORD_FILES:
        raise LabError(f"{rel} appartient au labo lui-même.")
    return path


def read_file(lab: Lab, filename: str) -> str:
    path = _inside(lab, filename)
    if path.stat().st_size > 2_000_000:
        raise LabError(f"{filename} est trop gros pour être ouvert ici.")
    return path.read_text(encoding="utf-8", errors="replace")


def write_file(lab: Lab, filename: str, content: str) -> Path:
    path = _inside(lab, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    _emit(lab, "changed", filename)
    return path


def delete_file(lab: Lab, filename: str) -> None:
    _inside(lab, filename).unlink(missing_ok=True)
    _emit(lab, "changed", filename)


def variant_name(lab: Lab, source: str) -> str:
    """'variante_2.py' — the first name free beside `source`."""
    suffix = Path(source).suffix or Path(RUNTIMES[lab.runtime]["starter"]).suffix
    k = 2
    while (lab.path / f"variante_{k}{suffix}").exists():
        k += 1
    return f"variante_{k}{suffix}"


# ── Running, comparing ───────────────────────────────────────────────────────

def _target_cmd(lab: Lab, target: str, args: str) -> list[str]:
    path = _inside(lab, target)
    if not path.is_file():
        raise LabError(f"Il n'y a pas de fichier {target} dans le labo.")
    runner = _RUN_BY_SUFFIX.get(path.suffix.lower())
    if runner is None:
        raise LabError(f"Je ne sais pas exécuter un fichier {path.suffix or 'sans extension'} "
                       f"(.py, .js ou .sh).")
    if runner == ["python"] and lab.isolation == "folder":
        runner = [_install_cmd(lab, [])[0]]           # the lab's venv, by its path
    rel = path.relative_to(lab.path).as_posix()
    return runner + [rel] + _split_args(args)


def _split_args(args: str) -> list[str]:
    try:
        return shlex.split(args or "", posix=os.name != "nt")
    except ValueError as e:
        raise LabError(f"Arguments illisibles : {e}")


def _command_cmd(lab: Lab, command: str) -> list[str]:
    """A command line: through sh where the lab is closed, split into words
    (no pipes) in a plain folder."""
    if lab.isolation == "folder":
        return _split_args(command)
    return ["sh", "-c", command]


def run(lab: Lab, target: str = "", command: str = "", args: str = "",
        timeout: int | None = None, on_line: Callable[[str], None] | None = None) -> dict:
    """Run a file of the lab (or a command line) and keep the result.
    Returns the record written to runs.jsonl, the output whole."""
    if lab.status != "ready":
        raise LabError("Le labo n'est pas prêt" + (f" : {lab.error}" if lab.error else "."))
    target = target or ("" if command else RUNTIMES[lab.runtime]["starter"])
    inner = _command_cmd(lab, command) if command else _target_cmd(lab, target, args)
    what = command or " ".join([target, args]).strip()
    job = _begin(lab, f"exécution de {what}")
    r = {"exit": -1, "seconds": 0.0, "output": "", "timed_out": False, "stopped": False}
    try:
        r = _exec(lab, inner, job, network=lab.network,
                  timeout=max(1, min(int(timeout or lab.timeout), MAX_TIMEOUT)), on_line=on_line)
    finally:
        rec = {"kind": "run", "target": what, "network": lab.network, **r}
        output = rec["output"]
        rec = _record(lab, rec)
        _end(lab, describe(rec))
    rec["output"] = output
    return rec


def compare(lab: Lab, targets: list[str], runs: int = 3, args: str = "",
            timeout: int | None = None, on_line: Callable[[str], None] | None = None) -> dict:
    """Run each file `runs` times, in turn, and set them side by side: did it
    succeed, how long (the median), and is its output the same as the
    others'. Returns the record written to runs.jsonl."""
    targets = [t for t in dict.fromkeys(t.strip() for t in targets) if t]
    if len(targets) < 2:
        raise LabError("Il faut au moins deux fichiers à comparer.")
    if lab.status != "ready":
        raise LabError("Le labo n'est pas prêt.")
    runs = max(1, min(int(runs or 3), MAX_COMPARE_RUNS))
    cmds = {t: _target_cmd(lab, t, args) for t in targets}
    job = _begin(lab, f"comparaison de {len(targets)} fichiers × {runs}")
    times: dict[str, list[float]] = {t: [] for t in targets}
    exits: dict[str, list[int]] = {t: [] for t in targets}
    outputs: dict[str, str] = {}
    try:
        for i in range(runs):
            for t in targets:
                if job.stopped:
                    break
                note = f"── {t} · essai {i + 1}/{runs}"
                _emit(lab, "line", note)
                if on_line:
                    on_line(note)
                r = _exec(lab, cmds[t], job, network=lab.network,
                          timeout=max(1, min(int(timeout or lab.timeout), MAX_TIMEOUT)),
                          on_line=on_line)
                times[t].append(r["seconds"])
                exits[t].append(-9 if r["timed_out"] else r["exit"])
                outputs[t] = r["output"]
    finally:
        results = []
        for t in targets:
            if not times[t]:
                continue
            results.append({"target": t, "runs": len(times[t]),
                            "ok": all(code == 0 for code in exits[t]), "exits": exits[t],
                            "median": round(median(times[t]), 4),
                            "min": round(min(times[t]), 4), "max": round(max(times[t]), 4),
                            "output": outputs.get(t, "")[-OUTPUT_LOG // 2:]})
        same = len({_norm(outputs.get(r["target"], "")) for r in results}) == 1 if results else False
        rec = {"kind": "compare", "target": " ⇄ ".join(targets), "runs": runs,
               "results": results, "same_output": same, "stopped": job.stopped,
               "exit": 0 if results and all(r["ok"] for r in results) else 1,
               "seconds": round(sum(sum(v) for v in times.values()), 3)}
        rec["verdict"] = verdict(rec)
        rec = _record(lab, rec)
        _end(lab, rec["verdict"])
    return rec


def _norm(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip().splitlines())


def verdict(rec: dict) -> str:
    """One sentence on a comparison: the fastest that works, by how much,
    and whether they all printed the same thing."""
    res = rec.get("results") or []
    good = sorted((r for r in res if r["ok"]), key=lambda r: r["median"])
    if not good:
        return "Aucune version ne s'est terminée sans erreur."
    best = good[0]
    parts = [f"{best['target']} est le plus rapide ({fmt_seconds(best['median'])} en médiane)"]
    if len(good) > 1 and best["median"] > 0:
        ratio = f"{good[1]['median'] / best['median']:.1f}".replace(".", ",")
        parts.append(f"{ratio}× plus rapide que {good[1]['target']}")
    failed = [r["target"] for r in res if not r["ok"]]
    if failed:
        parts.append("en erreur : " + ", ".join(failed))
    parts.append("mêmes résultats" if rec.get("same_output") else "les sorties diffèrent")
    return ", ".join(parts) + "."


def fmt_seconds(s: float) -> str:
    if s < 0.01:
        return f"{s * 1000:.1f} ms".replace(".", ",")
    if s < 1:
        return f"{s * 1000:.0f} ms"
    if s < 60:
        return f"{s:.2f} s".replace(".", ",")
    return f"{int(s // 60)} min {int(s % 60):02d} s"


def describe(rec: dict) -> str:
    """One line on a run, for the page and the log."""
    if rec.get("kind") == "compare":
        return rec.get("verdict") or verdict(rec)
    if rec.get("stopped"):
        state = "arrêté"
    elif rec.get("timed_out"):
        state = "trop long, arrêté"
    elif rec.get("exit") == 0:
        state = "réussi"
    else:
        state = f"erreur (code {rec.get('exit')})"
    return f"{rec.get('target', '')} · {state} · {fmt_seconds(float(rec.get('seconds') or 0))}"


# ── The tool Jarvis calls ────────────────────────────────────────────────────

def _tail(text: str, n: int = 1200) -> str:
    text = (text or "").strip()
    return text if len(text) <= n else "…" + text[-n:]


def _summary(lab: Lab) -> str:
    last = next(iter(history(lab, 5)), None)
    return (f"« {lab.name} » — {RUNTIMES[lab.runtime]['label']}, "
            f"{ISOLATIONS[lab.isolation]['label']}, "
            f"{'internet allowed' if lab.network else 'no internet while running'}, "
            f"packages: {', '.join(lab.packages) or 'none'}, status: {lab.status}"
            + (f" ({lab.error})" if lab.error else "")
            + (f", files: {', '.join(files(lab)[:12])}")
            + (f", last: {describe(last)}" if last else ""))


def lab_tool(parameters: dict, player=None) -> str:
    from core import confirm, jobs

    p = parameters or {}
    action = str(p.get("action") or "list").strip().lower()
    name = str(p.get("name") or "").strip()
    try:
        if action == "list":
            labs = list_labs()
            if not labs:
                return "The user has no lab yet. Offer to create one (language, packages)."
            return "Labs, last used first:\n" + "\n".join("- " + _summary(x) for x in labs[:10])

        if action == "create":
            new = create(name or f"Labo {len(list_labs()) + 1}",
                         runtime=str(p.get("language") or "python").lower(),
                         isolation=str(p.get("isolation") or "").lower(),
                         packages=p.get("packages") or "", network=bool(p.get("network")),
                         timeout=int(p.get("timeout") or DEFAULT_TIMEOUT),
                         description=str(p.get("description") or ""))
            content = str(p.get("content") or "")
            if content:
                write_file(new, str(p.get("file") or RUNTIMES[new.runtime]["starter"]), content)

            def work(progress):
                setup(new, progress)
                return (f"The lab « {new.name} » is ready ({_summary(new)}). Tell the user in "
                        f"one sentence; offer to run something in it.")

            jobs.start(player, f"Labo — création de « {new.name} »", work)
            return (f"Creating the lab « {new.name} » ({RUNTIMES[new.runtime]['label']}, "
                    f"{ISOLATIONS[new.isolation]['label']}) in the background — say so in one "
                    f"short sentence; you will be told when it is ready. It is on the "
                    f"LABORATOIRE page.")

        target = get(name)
        if action == "status":
            return _summary(target)

        if action == "open":
            if player is not None and hasattr(player, "open_lab"):
                player.open_lab(target.key)
            return f"The LABORATOIRE page shows « {target.name} »."

        if action == "write":
            filename = str(p.get("file") or RUNTIMES[target.runtime]["starter"])
            write_file(target, filename, str(p.get("content") or ""))
            return f"Wrote {filename} in « {target.name} ». Run it with action=run if asked."

        if action == "install":
            pkgs = p.get("packages") or ""

            def work(progress):
                install(target, pkgs, progress)
                return (f"Installed {', '.join(split_packages(pkgs))} in « {target.name} ». "
                        f"Tell the user in one sentence.")

            _check_packages(split_packages(pkgs))
            jobs.start(player, f"Labo — installation dans « {target.name} »", work)
            return "Installing in the background — say so in one short sentence."

        if action == "run":
            filename, command = str(p.get("file") or ""), str(p.get("command") or "")
            if p.get("content"):
                filename = filename or RUNTIMES[target.runtime]["starter"]
                write_file(target, filename, str(p["content"]))

            def work(progress):
                progress(f"exécution dans « {target.name} »")
                rec = run(target, filename, command, str(p.get("args") or ""),
                          int(p.get("timeout") or 0) or None)
                return (f"Lab run finished: {describe(rec)}. Output (end):\n{_tail(rec['output'])}\n"
                        f"Tell the user the result briefly, in their language; explain an "
                        f"error if there is one.")

            jobs.start(player, f"Labo — exécution dans « {target.name} »", work)
            return "Running in the lab in the background — say so in a few words."

        if action == "compare":
            names = split_packages(str(p.get("files") or ""))

            def work(progress):
                progress(f"comparaison dans « {target.name} »")
                rec = compare(target, names, int(p.get("runs") or 3), str(p.get("args") or ""))
                rows = "\n".join(f"- {r['target']}: {'ok' if r['ok'] else 'failed'}, median "
                                 f"{fmt_seconds(r['median'])} over {r['runs']} runs"
                                 for r in rec["results"])
                return (f"Comparison done in « {target.name} »:\n{rows}\n"
                        f"{'Same output' if rec['same_output'] else 'Outputs differ'}. "
                        f"Verdict (French): {rec['verdict']}\nTell the user briefly.")

            if len(names) < 2:
                return "Give at least two files to compare (files='a.py, b.py')."
            jobs.start(player, f"Labo — comparaison dans « {target.name} »", work)
            return "Comparing in the background — say so in a few words."

        if action == "delete":
            return confirm.request(
                f"lab-delete:{target.key}", f"Supprimer le labo « {target.name} »",
                f"Son dossier et tout ce qu'il contient : {target.path}",
                lambda: (delete(target), f"Lab « {target.name} » deleted.")[1])

        return f"Unknown action '{action}' (create, install, write, run, compare, list, status, open, delete)."
    except LabError as e:
        return f"Lab: {str(e).rstrip('.')}. Tell the user in one short sentence, in their language."


TOOL = {
    "name": "lab",
    "description": (
        "LABORATOIRE: isolated environments (a Docker container, a sandbox or a folder of "
        "their own) to try code without touching the user's system — install packages, "
        "write and run scripts, compare two solutions (speed, same output). Use this, not "
        "code_helper, when the user wants to test, experiment, try a library or compare "
        "approaches safely. create (language, packages; isolation empty = the safest "
        "available), install, write (file + content), run (file or command; content to "
        "write it first), compare (files), list, status, open (shows the page), delete. "
        "create, install, run and compare finish in the background."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING",
                       "description": "create | install | write | run | compare | list | status | open | delete"},
            "name": {"type": "STRING", "description": "The lab's name; empty = the last one used"},
            "language": {"type": "STRING", "description": "create: python | node | shell"},
            "isolation": {"type": "STRING",
                          "description": "create: docker | sandbox | folder; empty = the safest available"},
            "packages": {"type": "STRING",
                         "description": "create/install: packages, comma-separated (pandas, numpy==2.1)"},
            "file": {"type": "STRING", "description": "write/run: file name in the lab, e.g. main.py"},
            "content": {"type": "STRING", "description": "write/run/create: the whole file content"},
            "command": {"type": "STRING", "description": "run: a command line instead of a file"},
            "args": {"type": "STRING", "description": "run/compare: arguments for the script"},
            "files": {"type": "STRING", "description": "compare: two or more files, comma-separated"},
            "runs": {"type": "INTEGER", "description": "compare: runs per file (1-10, default 3)"},
            "network": {"type": "BOOLEAN", "description": "create: allow the internet while scripts run"},
            "timeout": {"type": "INTEGER", "description": "Seconds a run may take (default 60)"},
            "description": {"type": "STRING", "description": "create: what the lab is for"},
        },
        "required": ["action"],
    },
    "handler": lab_tool,
}

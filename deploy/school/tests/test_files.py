"""A dry reading of the files for a server: every path, port, name, user and setting in them exists and fits the others. Nothing is built and nothing is started here."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import headers  # noqa: E402
import server as tool  # noqa: E402

read = lambda name: (HERE / name).read_text("utf-8")
LONG = ("blue", "green", "keeper", "front", "database")


@pytest.fixture(scope="module")
def compose(tmp_path_factory) -> dict:
    """The compose file as Docker's own command understands it. That command only reads; the program of Docker behind it need not run."""
    if not shutil.which("docker"):
        pytest.skip("the command line of Docker is not here")
    at = tmp_path_factory.mktemp("etc")
    for name in ("service.env", "keeper.env", "database_password"):
        (at / name).write_text("A=b\n", "utf-8")
    (at / "school.env").write_text(f"SCHOOL_HOST=school.example.com\nSCHOOL_SETTINGS={at.as_posix()}\nSCHOOL_BACKUP_PLACE=/mnt/second\nSCHOOL_COPIES=2\n", "utf-8")
    (at / "versions.env").write_text("SCHOOL_BLUE=a1\nSCHOOL_GREEN=b2\nSCHOOL_NOW=a1\n", "utf-8")
    done = subprocess.run(["docker", "compose", "--env-file", str(at / "school.env"), "--env-file", str(at / "versions.env"), "-f", str(HERE / "compose.yml"),
                           "--profile", "blue", "--profile", "green", "--profile", "tool", "config", "--format", "json"], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_every_container_has_only_what_it_needs(compose):
    for name, s in compose["services"].items():
        assert s["read_only"] and s["cap_drop"] == ["ALL"] and not s.get("cap_add") and not s.get("privileged"), name
        assert "no-new-privileges:true" in s["security_opt"] and s["init"] is True, name
        assert re.fullmatch(r"[1-9]\d*:[1-9]\d*", s["user"]), f"{name} runs as root"
        assert int(s["mem_limit"]) > 0 and s["logging"]["options"] == {"max-size": "10m", "max-file": "5"}, name
        assert s["restart"] == ("unless-stopped" if name in LONG else "no"), name
        assert not any("docker.sock" in str(v) for v in s.get("volumes", [])), name
    assert {n for n, s in compose["services"].items() if s.get("ports")} == {"front"}
    assert {p["published"] for p in compose["services"]["front"]["ports"]} == {"80", "443"}
    assert compose["networks"]["inside"]["internal"] is True


def test_who_reaches_what(compose):
    s = compose["services"]
    for name in ("database", "keeper", "tables", "lay-pages"):
        assert s[name]["network_mode"] == "none", name
    assert set(s["blue"]["networks"]) == set(s["green"]["networks"]) == {"inside", "out"} and set(s["front"]["networks"]) == {"inside", "outside"}
    assert s["blue"]["environment"]["SCHOOL_PROXY"] == s["front"]["networks"]["inside"]["ipv4_address"]
    mounts = {n: {v["target"]: v.get("read_only", False) for v in x.get("volumes", [])} for n, x in s.items()}
    assert mounts["blue"]["/backup"] is True and mounts["keeper"]["/backup"] is False, "the service sees the copies and cannot touch them"
    assert mounts["front"]["/pages"] is True and "/data" in mounts["front"] and "/var/run/postgresql" not in mounts["front"]
    for name in ("blue", "green"):  # the login of the owner never reaches what answers the pages
        said = re.search(rf"^  {name}:.*?(?=^  \w|\Z)", read("compose.yml"), re.S | re.M)[0]
        assert "keeper.env" not in said
    assert "keeper.env" not in read("compose.yml").split("services:")[0]


def test_the_programs_and_ports_exist(compose):
    sys.path.insert(0, str(REPO))
    from school import __main__ as program
    if not (COMMANDS := getattr(program, "COMMANDS", None)):
        pytest.skip("the part of module 14 is not in this folder yet")
    for name, s in compose["services"].items():
        words = s.get("command") or []
        if words[:3] == ["python", "-m", "school"]:
            assert words[3] in COMMANDS, f"{name}: python -m school {words[3]} does not exist here yet"
    assert re.search(r'CMD \["python", "-m", "school", "serve"\]', read("Dockerfile")) and "serve" in COMMANDS
    port = compose["services"]["blue"]["environment"]["SCHOOL_PORT"]
    assert f"EXPOSE {port}" in read("Dockerfile") and f":{port}/health" in str(compose["services"]["blue"]["healthcheck"])
    assert f"school-blue-1:{port}" in tool.now_caddy([f"school-blue-1:{port}"], "a1", "") and f"127.0.0.1:{port}" in tool.ASKS and f"-{{n}}:{port}" in read("server.py")
    assert 8900 == int(port)


def test_a_server_gets_every_setting_it_asks_for(compose, monkeypatch, tmp_path):
    """What the files and the first start give is exactly what `python -m school server` asks for."""
    sys.path.insert(0, str(REPO))
    from school import settings
    if not hasattr(settings, "missing"):
        pytest.skip("the part of module 14 is not in this folder yet")
    given = dict(compose["services"]["blue"]["environment"])
    for file in ("school.env.example", "service.env.example", "keeper.env.example"):
        for line in read(file).splitlines():
            assert line.startswith("#") or re.fullmatch(r"SCHOOL_[A-Z_]+=", line), f"{file}: only names, never a value"
    made = written(tmp_path, monkeypatch)
    names = lambda text: set(re.findall(r"^(SCHOOL_[A-Z_]+)=", text, re.M))
    assert names(made["service.env"]) == names(read("service.env.example"))
    assert names(made["keeper.env"]) == names(read("keeper.env.example")) - {"SCHOOL_NIGHT", "SCHOOL_CLEAN_UP"}
    assert names(made["school.env"]) == names(read("school.env.example"))
    for name in [n for n in os.environ if n.startswith("SCHOOL_")]:
        monkeypatch.delenv(name)
    for name, value in (given | dict(line.split("=", 1) for line in made["service.env"].splitlines()) | {"UAVATAR_SCHOOL_DATA": str(tmp_path / "data")}).items():
        if name != "A":
            monkeypatch.setenv(name, value)
    assert settings.missing() == []
    assert settings.serving()["host"] == given["SCHOOL_LISTEN"], "the service does not listen in its container: see `for others` in the hand-back of the builder server"


def written(tmp_path: Path, monkeypatch) -> dict[str, str]:
    """The files of the first start, with the keys from the school's own program."""
    from school import keys

    def run(words, **_):  # noqa: ANN001, ANN202
        keys.make(Path(next(w for w in words if w.endswith(":/new")).removesuffix(":/new")) / "keys.env")
        return subprocess.CompletedProcess(words, 0, "", "")
    monkeypatch.setattr(tool.os, "chown", lambda *_: None, raising=False)
    server = tool.Server(tmp_path / "etc", run=run)
    server.make_settings("school.example.com", "/mnt/second", 2, "a1")
    return {f.name: f.read_text("utf-8") for f in (tmp_path / "etc").iterdir() if f.is_file()}


def test_no_password_lies_in_a_file_of_the_repository():
    for file in HERE.rglob("*"):
        if file.is_file() and file.suffix != ".pyc" and "tests" not in file.parts:
            text = file.read_text("utf-8")
            assert not re.search(r"(?i)(password|secret|key)\w*\s*[=:]\s*[\"']?(?!/run/secrets/)[A-Za-z0-9+/]{20,}", text), file.name


def test_the_database_has_a_line_for_every_copy(compose):
    each = int(re.search(r"max_size=(\d+)", (REPO / "school/db.py").read_text("utf-8"))[1]) + 1  # and the one that hears the live messages
    words = compose["services"]["database"]["command"]
    most = int(next(w for w in words if str(w).startswith("max_connections=")).split("=")[1])
    assert 2 * 4 * each + 20 <= most < compose["services"]["database"]["pids_limit"] - 20


def test_what_the_image_copies_is_there():
    made_there = {"/opt/school/home", "/opt/school/env", "/build/frontend/dist-school"}
    for line in re.findall(r"^COPY (.+)$", read("Dockerfile"), re.M):
        words = [w for w in line.split() if not w.startswith("--")]
        for path in words[:-1]:
            assert path in made_there if "--from=" in line else (REPO / path).exists(), path
    out = read("Dockerfile.dockerignore").splitlines()
    assert out[1] == "*" and {"**/.env", "frontend/public/local-media", "**/*.env"} <= set(out), "what is private on a PC stays out"
    assert (REPO / "frontend/package-lock.json").is_file() and '"build:school"' in (REPO / "frontend/package.json").read_text("utf-8")
    assert "USER 10001:10001" in read("Dockerfile") and "USER 10002:10002" in read("front.Dockerfile")
    assert not re.search(r"^(ENV|ARG).*(KEY|PASSWORD|SECRET)", read("Dockerfile"), re.M)


def test_the_way_through_the_server_in_front():
    text, changing = read("Caddyfile"), tool.now_caddy(["school-blue-1:8900", "school-blue-2:8900"], "b2", "a1")
    for t in (text, changing):
        assert t.count("{") == t.count("}"), "a bracket is missing"
    assert "import now/now.caddy" in text and "/front:/etc/caddy/now:ro" in read("compose.yml")
    assert set(re.findall(r"^\s+import (\w+)$", text, re.M)) == set(re.findall(r"^\((\w+)\)", changing, re.M)) == {"copies", "pages"}
    lesson = re.search(r"path_regexp lesson (\S+)", text)[1]
    sid = "0190b7a2-0000-7000-8000-000000000001"
    for path in (f"/classroom/sessions/{sid}", f"/classroom/sessions/{sid}/do", f"/classroom/live/{sid}", f"/camera/sessions/{sid}", f"/camera/attention/{sid}", f"/online/sessions/{sid}/door"):
        assert re.search(lesson, path)[1] == sid, path
    for path in ("/classroom/ticket", "/people/sign-in", f"/learning/quizzes/{sid}"):
        assert not re.search(lesson, path), path
    calls = (REPO / "school/modules/classroom/api.py").read_text("utf-8") + (REPO / "school/modules/camera/api.py").read_text("utf-8")
    assert '"/sessions/{id}' in calls
    assert "/pages/b2/headers.caddy" in changing and changing.index("/pages/b2/site") < changing.index("/pages/a1/site")
    assert f"unix//run/caddy/admin.sock" in text and "unix//run/caddy/admin.sock" in read("server.py") and "/run/caddy:" in read("compose.yml")
    assert "a1" not in tool.now_caddy(["x:1"], "b2", "")


def test_the_other_line_is_off_and_gives_nothing_away(compose, tmp_path):
    """LiveKit (docs/school/papers/ONLINE.md) starts only by its own word; from outside a browser reaches the way in and nothing else, and no room comes up by itself."""
    assert "line" not in compose["services"]
    assert not any("livekit" in json.dumps(s).lower() for s in compose["services"].values())
    for name in ("service.env", "keeper.env", "database_password", "line-server.env"):
        (tmp_path / name).write_text("A=b\n", "utf-8")
    done = subprocess.run(["docker", "compose", "-f", str(HERE / "compose.yml"), "--profile", "line", "config", "--format", "json"], capture_output=True, text=True, encoding="utf-8",
                          env=os.environ | {"SCHOOL_HOST": "school.example.com", "SCHOOL_SETTINGS": tmp_path.as_posix(), "SCHOOL_BACKUP_PLACE": "/mnt/second"})
    assert done.returncode == 0, done.stderr
    one = json.loads(done.stdout)["services"]["line"]
    assert one["read_only"] and one["cap_drop"] == ["ALL"] and one["user"] == "10003:10003" and "no-new-privileges:true" in one["security_opt"] and int(one["mem_limit"]) > 0
    assert {(p["published"], p["protocol"]) for p in one["ports"]} == {("7881", "tcp"), ("7882", "udp")}, "7880 makes and ends rooms: it stays inside"
    assert [v["target"] for v in one["volumes"]] == ["/etc/livekit.yaml"]
    said = read("livekit.yaml")
    assert re.search(r"^  auto_create: false", said, re.M) and re.search(r"^port: 7880", said, re.M) and not re.search(r"^keys:", said, re.M)
    way = re.search(r"handle_path /school-line/\* \{.*?\n\t\}", read("Caddyfile"), re.S)[0]
    assert re.search(r"@come path /rtc /rtc/\*\s+reverse_proxy @come line:7880\s+respond 404", way) and "twirp" not in way
    from_service = (REPO / "school/modules/online/livekit.py").read_text("utf-8") + (REPO / "school/modules/online/line.py").read_text("utf-8")
    for file in ("line.env.example", "line-server.env.example"):
        for line in read(file).splitlines():
            assert line.startswith("#") or re.fullmatch(r"[A-Z_]+=", line), f"{file}: only names, never a value"
    for name in re.findall(r"^([A-Z_]+)=", read("line.env.example"), re.M):
        assert name.removeprefix("LIVEKIT_") in from_service, name


def test_the_headers_fit_the_pages(tmp_path):
    good = "default-src 'self'; script-src 'self' 'sha256-{}'"
    page = '<html><head><link rel="icon" href="/a.svg"><script>go()</script><script type="module" src="/assets/x.js"></script></head></html>'
    (tmp_path / "assets").mkdir()
    (tmp_path / "a.svg").write_text("<svg/>", "utf-8")
    (tmp_path / "assets/x.js").write_text('fetch("/school-api/me");const a="http://www.w3.org/2000/svg"', "utf-8")
    (tmp_path / "school.html").write_text(page, "utf-8")
    import base64
    import hashlib
    mark = base64.b64encode(hashlib.sha256(b"go()").digest()).decode()
    assert headers.misfits(tmp_path, good.format(mark)) == []
    assert headers.misfits(tmp_path, good.format("x")) == ["school.html has a script of its own whose hash is not in the policy"]
    (tmp_path / "assets/x.js").write_text('fetch("https://tracker.example.net/a")', "utf-8")
    assert headers.misfits(tmp_path, good.format(mark)) == ["assets/x.js calls tracker.example.net", "assets/x.js names tracker.example.net"]
    (tmp_path / "school.html").write_text(page.replace("/assets/x.js", "https://cdn.example.net/x.js"), "utf-8")
    assert "school.html loads https://cdn.example.net/x.js" in headers.misfits(tmp_path, good.format(mark))
    assert headers.block({"A": "b"}) == 'header {\n\tA "b"\n}\n'


def test_the_built_pages_of_this_pc_fit():
    """When a build lies here. The build of a server looks again, and stops when something does not fit."""
    site = REPO / "frontend/dist-school"
    sys.path.insert(0, str(REPO))
    from school import settings
    if not (site / "school.html").is_file() or not hasattr(settings, "page_headers"):
        pytest.skip("no built pages here, or module 14 is not in this folder yet")
    assert headers.misfits(site, settings.page_headers()["Content-Security-Policy"]) == []


def test_the_clocks_name_programs_that_are_there():
    for file in (HERE / "clocks").glob("*.service"):
        words = re.search(r"^ExecStart=(.+)$", file.read_text("utf-8"), re.M)[1].split()
        assert words[0] == "/usr/bin/python3" and (HERE / words[1].removeprefix("/opt/uavatar/deploy/school/")).is_file()
        assert file.with_suffix(".timer").is_file()

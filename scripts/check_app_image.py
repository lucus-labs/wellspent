"""Check that an app image works, with a made-up database, people and passwords.

Build the image first, then name it: python scripts/check_app_image.py wellspent-check

It starts the image with the files in deploy/, under a project name, ports and networks of
its own. Everything it creates in Docker has its label, and it removes only what has that
label. It never removes the image.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import secrets
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from email.message import Message
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
LABEL = "wellspent.image-check"
UPDATES = "/app/app/modules/migrations/versions"
PUBLIC_PATH = "/wellspent"
PROVIDER = "id.test"

# Compose reads settings from the environment, so only what Docker itself needs is passed on.
KEPT = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG")
# The networks an installed copy uses unless it's told otherwise. It may be stopped.
INSTALLED = ("172.30.57.0/24", "172.30.58.0/24")

# Answers with what the API is told about each request, in place of the real API.
ECHO_APP = """
import json

async def app(scope, receive, send):
    if scope["type"] != "http":
        raise RuntimeError("Only HTTP")
    seen = json.dumps({"scheme": scope["scheme"], "client": scope["client"][0]})
    headers = [(b"content-type", b"application/json")]
    await send({"type": "http.response.start", "status": 200, "headers": headers})
    await send({"type": "http.response.body", "body": seen.encode()})
"""

# A made-up identity provider. It only has to describe itself.
PROVIDER_APP = """
import http.server, json, ssl, sys
issuer = sys.argv[1]
about = json.dumps({
    "issuer": issuer,
    "authorization_endpoint": issuer + "/authorize",
    "token_endpoint": issuer + "/token",
    "jwks_uri": issuer + "/keys",
    "id_token_signing_alg_values_supported": ["RS256"],
    "code_challenge_methods_supported": ["S256"],
}).encode()

class Provider(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(about)

server = http.server.HTTPServer(("", 443), Provider)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("/provider/provider.crt", "/provider/provider.key")
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
"""

# The image has no "ps", so this reads the same facts from /proc.
LIST_PROGRAMS = """
import json, pathlib
found = []
for folder in pathlib.Path("/proc").glob("[0-9]*"):
    try:
        command = (folder / "cmdline").read_bytes().replace(b"\\0", b" ").decode()
        lines = (folder / "status").read_text().splitlines()
    except OSError:
        continue
    status = dict(line.split(":", 1) for line in lines)
    found.append({
        "pid": int(folder.name),
        "command": command,
        "user": int(status["Uid"].split()[1]),
        "rights": int(status["CapEff"], 16),
    })
print(json.dumps(found))
"""

ASK_WITH_HEADERS = """
import http.client, sys
api = http.client.HTTPConnection("app", 80, timeout=5)
headers = {"X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.9"}
api.request("GET", "/api/anything", headers=headers)
print(api.getresponse().read().decode())
"""


class CheckFailed(Exception):
    pass


class Stopped(BaseException):
    """Someone asked the script to stop."""


def expect(condition: object, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def docker(
    *arguments: str,
    env: Mapping[str, str] | None = None,
    text: str | None = None,
    timeout: float = 420,
) -> str:
    """Run Docker, and stop with what it said if that fails."""
    kept = {name: os.environ[name] for name in KEPT if name in os.environ}
    result = subprocess.run(
        ["docker", *arguments],
        env={**kept, **(env or {})},
        input=text,
        stdin=subprocess.DEVNULL if text is None else None,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    if result.returncode:
        raise CheckFailed(f"docker {arguments[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def free_network(taken: Sequence[str]) -> str:
    """Return the start of a free /24 range, such as 172.31.20."""
    used = [ipaddress.ip_network(subnet) for subnet in (*INSTALLED, *taken)]
    first = secrets.randbelow(512)
    for step in range(512):
        number = (first + step) % 512
        start = f"172.{30 + number // 256}.{number % 256}"
        network = ipaddress.ip_network(f"{start}.0/24")
        if not any(network.overlaps(other) for other in used if other.version == 4):
            return start
    raise CheckFailed("No network range is free.")


def networks_in_use() -> list[str]:
    ids = docker("network", "ls", "--quiet").split()
    template = "{{range .IPAM.Config}}{{println .Subnet}}{{end}}"
    return docker("network", "inspect", *ids, "--format", template).split()


def free_ports(count: int) -> list[str]:
    sockets = [socket.create_server(("127.0.0.1", 0)) for _ in range(count)]
    ports = [str(item.getsockname()[1]) for item in sockets]
    for item in sockets:
        item.close()
    return ports


def remove_labelled(label: str) -> None:
    """Remove the containers, networks and volumes with this label, and nothing else."""
    kinds: tuple[tuple[str, list[str], list[str]], ...] = (
        ("container", ["--all"], ["--force", "--volumes"]),
        ("network", [], []),
        ("volume", [], ["--force"]),
    )
    problem = ""
    empty = 0
    # Docker may still be finishing something that was started just before the script was
    # stopped, so look until there's nothing left twice in a row.
    for _ in range(20):
        found = False
        for kind, every, force in kinds:
            listed = docker(
                kind, "ls", *every, "--quiet", "--filter", f"label={label}"
            ).split()
            for name in listed:
                found = True
                try:
                    docker(kind, "rm", *force, name)
                except CheckFailed as error:
                    problem = str(error)
        empty = 0 if found else empty + 1
        if empty == 2:
            return
        time.sleep(1)
    raise CheckFailed(f"Something with the label {label} is left. {problem}")


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: object, **__: object) -> None:
        return None


class Browser:
    """Keeps cookies, as a browser does, but doesn't follow redirects."""

    def __init__(self, address: str, certificate: Path | None = None) -> None:
        self.address = address
        handlers: list[urllib.request.BaseHandler] = [
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(CookieJar()),
            NoRedirects(),
        ]
        if certificate:
            context = ssl.create_default_context(cafile=str(certificate))
            handlers.append(urllib.request.HTTPSHandler(context=context))
        self.opener = urllib.request.build_opener(*handlers)

    def ask(
        self, path: str, method: str = "GET", data: object = None, token: str = ""
    ) -> tuple[int, Message, str]:
        headers = {"Content-Type": "application/json", "X-CSRF-Token": token}
        parts = urlsplit(self.address)
        headers["Origin"] = f"{parts.scheme}://{parts.netloc}"
        body = None if data is None else json.dumps(data).encode()
        request = urllib.request.Request(
            self.address + path, body, headers, method=method
        )
        try:
            with self.opener.open(request, timeout=30) as answer:
                return answer.status, answer.headers, answer.read().decode()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.headers, error.read().decode()

    def json(self, path: str, **request: Any) -> Any:
        status, _, body = self.ask(path, **request)
        expect(status in (200, 201, 204), f"{path} answered {status}.")
        return json.loads(body) if body else None


def answers(port: str) -> bool:
    """Say whether anything at all answers a request on this port."""
    connection = http.client.HTTPConnection("127.0.0.1", int(port), timeout=2)
    try:
        connection.request("GET", "/health")
        connection.getresponse()
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()
    return True


def wait_until(ready: Callable[[], object], message: str, seconds: float = 90) -> None:
    end = time.monotonic() + seconds
    while not ready():
        expect(time.monotonic() < end, message)
        time.sleep(0.5)


def update_file(number: str, after: str, *statements: str) -> str:
    """Write a made-up database update."""
    lines = "".join(f"    op.execute({statement!r})\n" for statement in statements)
    return (
        "from alembic import op\n\n"
        f"revision = {number!r}\ndown_revision = {after!r}\n"
        "branch_labels = None\ndepends_on = None\n\n\n"
        f"def upgrade():\n{lines}"
    )


class ImageCheck:
    def __init__(self, image: str, folder: Path) -> None:
        self.image = image
        self.folder = folder
        self.project = f"wellspent-check-{secrets.token_hex(4)}"
        self.label = f"{LABEL}={self.project}"
        self.step_name = "preparing"
        self.network = ""
        self.port = ""
        self.settings: dict[str, str] = {}

        # Every one of these is made up, and none may show in the app's log.
        self.private = {
            name: f"{name}-{secrets.token_hex(12)}"
            for name in ("postgres", "csrf", "oidc", "password", "value")
        }
        self.private["csrf"] += secrets.token_hex(12)

    # Docker

    def write(self, name: str, text: str, mode: int = 0o644) -> str:
        path = self.folder / name
        path.touch(mode=mode)
        path.write_text(text, encoding="utf-8")
        return str(path)

    def make_certificate(self, name: str, host: str) -> None:
        key, certificate = (
            str(self.folder / f"{name}.{end}") for end in ("key", "crt")
        )
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
            + ["-subj", f"/CN={host}", "-addext", f"subjectAltName=DNS:{host}"]
            + ["-addext", "keyUsage=critical,digitalSignature,keyCertSign"]
            + ["-keyout", key, "-out", certificate],
            check=True,
            capture_output=True,
        )

    def prepare(self) -> None:
        self.network = free_network(networks_in_use())
        self.port, https = free_ports(2)
        self.address = f"https://localhost:{https}"
        self.make_certificate("local", "localhost")
        self.make_certificate("provider", PROVIDER)
        database = (
            f"postgresql://wellspent:{self.private['postgres']}@db:5432/wellspent"
        )
        self.files = {
            "postgres_password": self.private["postgres"],
            "database_url": database,
            "auth_csrf": self.private["csrf"],
            "local_auth_csrf": self.private["csrf"],
            "oidc_client_secret": self.private["oidc"],
        }
        for name, text in self.files.items():
            self.write(name, text, 0o600)
        self.settings = {
            "APP_PORT": self.port,
            "LOCAL_HTTPS_PORT": https,
            "FRONTEND_SUBNET": f"{self.network}.0/24",
            "LOCAL_PROXY_SUBNET": f"{self.network}.0/24",
            "LOCAL_PROXY_POOL": f"{self.network}.0/25",
            "LOCAL_PROXY_IP": f"{self.network}.254",
            "LOCAL_TLS_CERT_FILE": str(self.folder / "local.crt"),
            "LOCAL_TLS_KEY_FILE": str(self.folder / "local.key"),
            "LOCAL_CSRF_FILE": str(self.folder / "local_auth_csrf"),
            # Wrong on purpose, so the app works only if it reads the files.
            "POSTGRES_PASSWORD": "not-the-password",
        }

    def compose(self, *arguments: str, text: str | None = None) -> str:
        files = (
            ROOT / "deploy" / "docker-compose.yml",
            ROOT / "deploy" / "docker-compose.local-https.yml",
            ROOT / "deploy" / "docker-compose.secrets.example.yml",
            self.folder / "override.json",
        )
        options = ["--project-name", self.project, "--env-file", os.devnull]
        for file in files:
            options += ["--file", str(file)]
        return docker(
            "compose",
            "--progress",
            "quiet",
            *options,
            *arguments,
            env=self.settings,
            text=text,
        )

    def start(
        self,
        *services: str,
        environment: Mapping[str, str],
        mounts: Mapping[str, str] | None = None,
        wait: bool = True,
    ) -> None:
        """Replace the app's container with one that has these settings and files."""
        labels = {LABEL: self.project}
        app = {
            "image": self.image,
            "pull_policy": "never",
            "labels": labels,
            "environment": dict(environment),
            "volumes": [
                f"{self.folder / name}:{target}:ro"
                for name, target in (mounts or {}).items()
            ],
        }
        override = {
            "services": {
                "app": app,
                "db": {"labels": labels},
                "local-https": {"labels": labels},
            },
            "networks": {name: {"labels": labels} for name in ("data", "frontend")},
            "volumes": {"postgres-data": {"labels": labels}},
            "secrets": {name: {"file": str(self.folder / name)} for name in self.files},
        }
        self.write("override.json", json.dumps(override))
        if (self.folder / "started").exists():
            self.check_log()
        self.write("started", "")
        waiting = ["--wait", "--wait-timeout", "240"] if wait else []
        self.compose(
            "up", "--detach", "--no-build", "--force-recreate", *waiting, *services
        )

    def app(self) -> str:
        return self.compose("ps", "--all", "--quiet", "app")

    def state(self, field: str) -> str:
        return docker("inspect", "--format", f"{{{{{field}}}}}", self.app())

    def in_app(self, *command: str) -> str:
        return docker("exec", self.app(), *command)

    def beside_app(self, address: str, *command: str) -> str:
        """Run something from the image in another container on the app's network."""
        network = f"{self.project}_frontend"
        options = ["--rm", "--label", self.label, "--network", network, "--ip", address]
        return docker("run", *options, self.image, *command)

    def database(self, question: str) -> str:
        command = ["psql", "-U", "wellspent", "-d", "wellspent", "-Atc", question]
        return self.compose("exec", "-T", "db", *command)

    def log(self) -> str:
        container = self.app()
        if not container:
            return ""
        result = subprocess.run(
            ["docker", "logs", container],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=True,
        )
        return result.stdout

    def check_log(self) -> None:
        """The app's log must never have a password or a private value."""
        log = self.log()
        expect(log, "The app's log is empty, so it couldn't be searched.")
        for name, value in self.private.items():
            expect(value not in log, f"The app's log has the made-up {name}.")

    # The checks

    @contextmanager
    def step(self, name: str) -> Iterator[None]:
        self.step_name = name
        yield
        print(f"ok: {name}", flush=True)

    def run(self) -> None:
        with self.step("prepare made-up settings"):
            self.prepare()
        signed_in = {
            "AUTH_MODE": "both",
            "PUBLIC_BASE_URL": self.address + PUBLIC_PATH,
            "OIDC_ISSUER": f"https://{PROVIDER}",
            "OIDC_CLIENT_ID": "wellspent-check",
            "OIDC_CA_FILE": "/run/provider.crt",
        }
        certificate = {"provider.crt": "/run/provider.crt"}
        with self.step("start with a public path, sign-in and passwords in files"):
            self.start(environment=signed_in, mounts=certificate)
        browser = Browser(self.address, self.folder / "local.crt")
        with self.step("page, files, API and redirects under the public path"):
            self.check_public_path(browser)
        with self.step("sign in with a password"):
            self.create_administrator()
            self.sign_in(browser)
            token = browser.json(f"{PUBLIC_PATH}/api/auth/session")["csrf_token"]
            profile = {"name": "Riley Example", "birth_date": "1980-02-03"}
            browser.json(
                f"{PUBLIC_PATH}/api/household-profile",
                method="PUT",
                data=profile,
                token=token,
            )
        with self.step("start sign-in with an identity provider"):
            self.check_provider()
        with self.step("data is still there in a new container"):
            before = self.app()
            self.start(environment=signed_in, mounts=certificate)
            expect(self.app() != before, "The container wasn't replaced.")
            again = Browser(self.address, self.folder / "local.crt")
            self.sign_in(again)
            saved = again.json(f"{PUBLIC_PATH}/api/household-profile")
            expect("Riley Example" in json.dumps(saved), "The household is gone.")
        with self.step("Nginx has no settings and no root rights"):
            self.check_nginx()
        with self.step("the app comes back when either program stops"):
            self.check_restart("uvicorn", "TERM")
            self.check_restart("nginx: master", "KILL")
        with self.step("Docker's stop signal ends both programs"):
            docker("stop", "-t", "60", self.app())
            code = self.state(".State.ExitCode")
            # It's 1 if start.sh had to give up on a program that didn't stop.
            expect(code == "0", f"The app stopped with {code} instead of 0.")
        with self.step("forwarding headers count only from the trusted address"):
            self.check_forwarding()
        signed_out = {
            "AUTH_MODE": "disabled",
            "PUBLIC_BASE_URL": f"http://localhost:{self.port}",
        }
        with self.step("sign-in off, without a public path"):
            self.start("app", environment=signed_out)
            local = Browser(f"http://localhost:{self.port}")
            expect(local.ask("/")[0] == 200, "The page doesn't open.")
            expect(local.ask("/api/health")[0] == 200, "The API doesn't answer.")
            status = local.ask("/api/household-profile")[0]
            expect(status == 503, f"A household route answered {status}, not 503.")
        self.check_updates(signed_out)
        with self.step("no private values in the last log"):
            self.check_log()

    def check_public_path(self, browser: Browser) -> None:
        status, _, page = browser.ask(f"{PUBLIC_PATH}/")
        expect(status == 200, f"The page answered {status}.")
        expect(f'<base href="{PUBLIC_PATH}/">' in page, "The page has the wrong base.")
        files = [
            part.split('"')[0].removeprefix("./").removeprefix(f"{PUBLIC_PATH}/")
            for name in ('src="', 'href="')
            for part in page.split(name)[1:]
        ]
        assets = [file for file in files if file.startswith("assets/")]
        expect(any(file.endswith(".js") for file in assets), "The page has no script.")
        expect(any(file.endswith(".css") for file in assets), "The page has no styles.")
        for file in assets:
            status, headers, _ = browser.ask(f"{PUBLIC_PATH}/{file}")
            kind = "javascript" if file.endswith(".js") else "css"
            expect(status == 200, f"{file} answered {status}.")
            if file.endswith((".js", ".css")):
                expect(kind in headers["Content-Type"], f"{file} has the wrong type.")
        for path in ("/health", "/ready", "/api/health"):
            status = browser.ask(PUBLIC_PATH + path)[0]
            expect(status == 200, f"{path} answered {status}.")
        status, headers, _ = browser.ask(PUBLIC_PATH)
        expect(status == 308, f"The path without its last slash answered {status}.")
        expect(headers["Location"] == f"{PUBLIC_PATH}/", "It redirects somewhere else.")
        # The API writes this address itself, from what Nginx tells it about the request.
        status, headers, _ = browser.ask(f"{PUBLIC_PATH}/api/health/")
        expect(status == 307, f"The API's redirect answered {status}.")
        found, right = headers["Location"], f"{self.address}{PUBLIC_PATH}/api/health"
        expect(found == right, f"The API redirects to {found}, not {right}.")
        for path in ("/", "/index.html", "/health", "/api/health", "/other/"):
            status = browser.ask(path)[0]
            expect(
                status == 404, f"{path}, outside the public path, answered {status}."
            )

    def create_administrator(self) -> None:
        password = self.private["password"]
        self.compose(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "app",
            "python",
            "-m",
            "app.modules.auth.bootstrap",
            "local",
            text=f"check-admin\n{password}\n{password}\n",
        )

    def sign_in(self, browser: Browser) -> None:
        token = browser.json(f"{PUBLIC_PATH}/api/auth/csrf")["csrf_token"]
        details = {"username": "check-admin", "password": self.private["password"]}
        browser.json(
            f"{PUBLIC_PATH}/api/auth/login", method="POST", data=details, token=token
        )

    def check_provider(self) -> None:
        issuer = f"https://{PROVIDER}"
        docker(
            *["run", "--detach", "--label", self.label],
            *["--network", f"{self.project}_frontend", "--network-alias", PROVIDER],
            *["--ip", f"{self.network}.202"],
            *["--volume", f"{self.folder}:/provider:ro"],
            *[self.image, "python", "-c", PROVIDER_APP, issuer],
        )
        # The provider needs a moment to start. Too many tries would be refused.
        for _ in range(4):
            time.sleep(2)
            browser = Browser(self.address, self.folder / "local.crt")
            token = browser.json(f"{PUBLIC_PATH}/api/auth/csrf")["csrf_token"]
            status, _, body = browser.ask(
                f"{PUBLIC_PATH}/api/auth/oidc/start", "POST", {}, token
            )
            if status == 200:
                break
        expect(status == 200, f"Starting sign-in answered {status}.")
        url = json.loads(body)["url"]
        expect(url.startswith(f"{issuer}/authorize?"), "It goes to the wrong place.")

    def programs(self) -> list[dict[str, Any]]:
        found = json.loads(self.in_app("python", "-c", LIST_PROGRAMS))
        return [item for item in found if "import json" not in item["command"]]

    def program(self, text: str) -> dict[str, Any]:
        found = [item for item in self.programs() if text in item["command"]]
        expect(len(found) == 1, f"Expected one {text}, but found {len(found)}.")
        return found[0]

    def check_nginx(self) -> None:
        master = self.program("nginx: master")
        # Nginx clears the text of its settings but not their length, so any length counts.
        read = f"print(len(open('/proc/{master['pid']}/environ', 'rb').read()))"
        expect(self.in_app("python", "-c", read) == "0", "Nginx was given settings.")
        workers = [
            item for item in self.programs() if "nginx: worker" in item["command"]
        ]
        expect(workers, "Nginx has no workers.")
        for worker in workers:
            expect(worker["user"] != 0, "Nginx handles requests as root.")
            expect(worker["rights"] == 0, "Nginx's workers have some of root's rights.")
        if sys.platform != "linux":
            print("skipped: only Linux keeps the secret files' permissions", flush=True)
            return
        for name in ("database_url", "auth_csrf", "oidc_client_secret"):
            file = f"/run/secrets/{name}"
            expect(self.can_read(0, file), f"The API can't read {name}.")
            for user in {worker["user"] for worker in workers}:
                expect(not self.can_read(user, file), f"Nginx's user can read {name}.")

    def can_read(self, user: int, file: str) -> bool:
        """Say whether this user can read a file in the app's container."""
        # Docker's own failures can also exit with 1, so "test" has to print its answer.
        ask = ["sh", "-c", 'test -r "$1"; echo "$?"', "sh", file]
        answer = docker("exec", "--user", str(user), self.app(), *ask)
        expect(answer in ("0", "1"), f"Asking who can read {file} gave {answer!r}.")
        return answer == "0"

    def check_restart(self, program: str, signal_name: str) -> None:
        before = int(self.state(".RestartCount"))
        pid = self.program(program)["pid"]
        self.in_app("sh", "-c", f"kill -{signal_name} {pid}")
        wait_until(
            lambda: int(self.state(".RestartCount")) > before,
            f"The app didn't restart after {program} stopped.",
        )
        wait_until(
            lambda: self.state(".State.Health.Status") == "healthy",
            f"The app didn't come back after {program} stopped.",
        )

    def check_forwarding(self) -> None:
        trusted, other = f"{self.network}.200", f"{self.network}.201"
        self.write("echo.py", ECHO_APP)
        environment = {
            "PUBLIC_BASE_URL": f"http://localhost:{self.port}",
            "AUTH_MODE": "disabled",
            "FORWARDED_ALLOW_IPS": trusted,
        }
        mounts = {"echo.py": "/app/app/main.py"}
        self.start("app", environment=environment, mounts=mounts)
        for address, expected in (
            (trusted, {"scheme": "https", "client": "203.0.113.9"}),
            (other, {"scheme": "http", "client": other}),
        ):
            seen = json.loads(
                self.beside_app(address, "python", "-c", ASK_WITH_HEADERS)
            )
            expect(seen == expected, f"From {address}, the API saw {seen}.")

    def refuses_to_start(self, *messages: str) -> None:
        """Wait for two restarts, and require that nothing answers at any time."""

        def restarted() -> bool:
            expect(not answers(self.port), "The app answered.")
            return int(self.state(".RestartCount")) >= 2

        wait_until(restarted, "The app didn't stop and try again.")
        log = self.log()
        for message in messages:
            expect(message in log, f"The app's log doesn't say: {message}")
        self.check_log()

    def check_updates(self, environment: Mapping[str, str]) -> None:
        find_newest = (
            "from alembic.config import Config; "
            "from alembic.script import ScriptDirectory as S; "
            "print(S.from_config(Config('/app/alembic.ini')).get_current_head())"
        )
        newest = self.in_app("python", "-c", find_newest)
        value = self.private["value"]
        table = "CREATE TABLE image_check (private text CONSTRAINT one_each UNIQUE)"
        insert = f"INSERT INTO image_check VALUES ('{value}')"
        self.write("900_works.py", update_file("900", newest, table, insert))
        self.write("901_fails.py", update_file("901", "900", insert))
        works = {"900_works.py": f"{UPDATES}/900_works.py"}
        both = {**works, "901_fails.py": f"{UPDATES}/901_fails.py"}
        version = "SELECT version_num FROM alembic_version"
        exists = "SELECT to_regclass('image_check') IS NOT NULL"

        with self.step("a failed database update stops the app and changes nothing"):
            self.start("app", environment=environment, mounts=both, wait=False)
            self.refuses_to_start(
                "Update 901 failed at line",
                "UniqueViolation (PostgreSQL code 23505)",
                "Table: image_check",
                "Rule: one_each",
            )
            expect(self.database(version) == newest, "The first update was kept.")
            expect(self.database(exists) == "f", "The first update's table was kept.")
        with self.step("a newer database stops the app and changes nothing"):
            self.start("app", environment=environment, mounts=works)
            expect(self.database(version) == "900", "The working update didn't run.")
            self.start("app", environment=environment, wait=False)
            self.refuses_to_start("The database is newer than this version")
            expect(self.database(version) == "900", "The database's version changed.")
            kept = self.database("SELECT count(*) FROM image_check")
            expect(kept == "1", "The database's data changed.")

    # The end

    def show_log(self) -> None:
        log = self.log()
        for name, value in self.private.items():
            log = log.replace(value, f"(made-up {name})")
        print(f"The app's log:\n{log}", file=sys.stderr)


def stop(number: int, _: object) -> None:
    raise Stopped(signal.Signals(number).name)


def main(arguments: Sequence[str]) -> int:
    if len(arguments) != 1 or arguments[0].startswith("-"):
        print("Use: python scripts/check_app_image.py <image>", file=sys.stderr)
        return 2
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, stop)
    folder = Path(tempfile.mkdtemp(prefix="wellspent-check-"))
    check = ImageCheck(arguments[0], folder)
    result = 1
    try:
        check.run()
        result = 0
    except Stopped as error:
        print(f"Stopped by {error} during: {check.step_name}", file=sys.stderr)
    except Exception as error:  # noqa: BLE001
        print(f"FAIL: {check.step_name}\n{error}", file=sys.stderr)
        try:
            check.show_log()
        except Exception:  # noqa: BLE001
            print("The app's log couldn't be read.", file=sys.stderr)
    finally:
        # Nothing may interrupt this part, or it would leave things behind.
        for number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(number, signal.SIG_IGN)
        try:
            remove_labelled(check.label)
        except (CheckFailed, subprocess.SubprocessError) as error:
            print(f"FAIL: cleaning up\n{error}", file=sys.stderr)
            result = 1
        shutil.rmtree(folder)
    if result == 0:
        print("The app image works.")
    return result


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Rehearse a release with small made-up images and a registry on this computer.

It runs the real steps from release_image.py: build, save and publish. In front of the registry
is a small server that stands in for GitHub's sign-in, and can refuse or break any request. It
can't reach GitHub's registry. It removes everything it starts, and nothing else.
"""

from __future__ import annotations

import base64
import http.client
import json
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import NamedTuple
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import release_image
from scripts.check_app_image import (
    CheckFailed,
    Stopped,
    docker,
    expect,
    free_ports,
    remove_labelled,
    stop,
)
from scripts.release_image import (
    PLATFORMS,
    REPOSITORY,
    Registry,
    Release,
    ReleaseError,
    SavedImage,
)

LABEL = "wellspent.rehearsal"
REGISTRY_IMAGE = (
    "registry:3.0.0"
    "@sha256:6c5666b861f3505b116bb9aa9b25175e71210414bd010d92035ff64018f9457e"
)
THIS_COMPUTER = "http://127.0.0.1:"
USER = "made-up-user"
FIRST, SECOND = "a" * 40, "b" * 40


class Fault(NamedTuple):
    status: int
    body: bytes = b"{}"
    # Do what was asked before giving the wrong answer.
    after: bool = False


def denied(status: int = 403, code: str = "DENIED") -> Fault:
    return Fault(status, json.dumps({"errors": [{"code": code}]}).encode())


Rule = Callable[[str, str], Fault | None]


class Front(ThreadingHTTPServer):
    """Stands in for GitHub: signs people in, and passes the rest to the registry."""

    daemon_threads = True

    def __init__(self, registry_port: str) -> None:
        super().__init__(("127.0.0.1", 0), FrontHandler)
        self.registry_port = int(registry_port)
        self.address = f"{THIS_COMPUTER}{self.server_port}"
        self.password, self.write, self.read = (
            secrets.token_urlsafe(24) for _ in range(3)
        )
        self.public = True
        self.rule: Rule = lambda *_: None


class FrontHandler(BaseHTTPRequestHandler):
    server: Front
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: object) -> None:
        pass

    def answer(
        self, status: int, body: bytes, headers: Sequence[tuple[str, str]] = ()
    ) -> None:
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def refuse(self, fault: Fault) -> None:
        self.answer(fault.status, fault.body)

    def handle_request(self) -> None:
        self.close_connection = True
        path = urlsplit(self.path).path
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        signed = self.headers.get("Authorization")
        if path == "/token":
            self.give_token(signed)
        elif path.startswith("/files/"):
            # GitHub keeps the parts of an image somewhere that must not get the token.
            if signed:
                self.refuse(denied(400))
            else:
                part = path.removeprefix("/files/")
                self.pass_on(f"/v2/{REPOSITORY}/blobs/{part}", b"")
        elif signed not in (
            f"Bearer {self.server.write}",
            f"Bearer {self.server.read}",
        ):
            self.refuse(denied(401, "UNAUTHORIZED"))
        elif signed != f"Bearer {self.server.write}" and (
            self.command != "GET" or not self.server.public
        ):
            self.refuse(denied())
        else:
            fault = self.server.rule(self.command, path)
            if fault and fault.after:
                self.pass_on(self.path, body, send=False)
            if fault:
                self.refuse(fault)
            elif self.command == "GET" and "/blobs/" in path:
                part = path.rpartition("/")[2]
                self.answer(307, b"", [("Location", f"/files/{part}")])
            else:
                self.pass_on(self.path, body)

    def give_token(self, signed: str | None) -> None:
        pair = f"{USER}:{self.server.password}".encode()
        if signed == f"Basic {base64.b64encode(pair).decode()}":
            token = self.server.write
        elif signed:
            return self.refuse(denied(401, "UNAUTHORIZED"))
        elif self.server.public:
            token = self.server.read
        else:
            return self.refuse(denied())
        self.answer(200, json.dumps({"token": token}).encode())

    def pass_on(self, path: str, body: bytes, send: bool = True) -> None:
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.registry_port, timeout=60
        )
        kept = {
            name: self.headers[name]
            for name in ("Host", "Accept", "Content-Type")
            if name in self.headers
        }
        try:
            connection.request(self.command, path, body, kept)
            answer = connection.getresponse()
            content = answer.read()
        except OSError:
            # As if there were no server at all.
            return
        finally:
            connection.close()
        if send:
            passed = ("Location", "Content-Type", "Docker-Content-Digest")
            headers = [
                (name, value) for name, value in answer.getheaders() if name in passed
            ]
            self.answer(answer.status, content, headers)

    do_GET = do_POST = do_PUT = handle_request


def rehearsal_registry(address: str, password: str) -> Registry:
    """Refuse every registry but one on this computer."""
    expect(address.startswith(THIS_COMPUTER), "That registry isn't on this computer.")
    return Registry(address, USER, password)


class Rehearsal:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.project = f"wellspent-rehearsal-{secrets.token_hex(4)}"
        self.label = f"{LABEL}={self.project}"
        self.step_name = "start"
        self.count = 0
        self.port = ""
        self.front: Front

    @contextmanager
    def step(self, name: str) -> Iterator[None]:
        self.step_name = name
        print(f"\n{name}", flush=True)
        yield
        print(f"ok: {name}", flush=True)

    def start(self) -> None:
        (self.port,) = free_ports(1)
        docker(
            *["run", "--detach", "--name", self.project, "--label", self.label],
            *["--publish", f"127.0.0.1:{self.port}:5000", REGISTRY_IMAGE],
        )
        self.wait()
        self.front = Front(self.port)
        Thread(target=self.front.serve_forever, daemon=True).start()

    def ask(self, method: str, path: str, accept: str = "") -> tuple[int, bytes]:
        """Ask the registry itself, not the server in front of it."""
        connection = http.client.HTTPConnection("127.0.0.1", int(self.port), timeout=10)
        try:
            connection.request(method, f"/v2/{path}", headers={"Accept": accept})
            answer = connection.getresponse()
            return answer.status, answer.read()
        finally:
            connection.close()

    def wait(self) -> None:
        end = time.monotonic() + 60
        while True:
            try:
                if self.ask("GET", "")[0] == 200:
                    return
            except (OSError, http.client.HTTPException):
                pass
            expect(time.monotonic() < end, "The registry didn't start.")
            time.sleep(0.2)

    def tags(self) -> dict[str, str]:
        """Return the hash that each tag refers to."""
        status, body = self.ask("GET", f"{REPOSITORY}/tags/list")
        expect(status in (200, 404), f"The list of tags answered {status}.")
        names = json.loads(body).get("tags") or [] if status == 200 else []
        return {name: release_image.digest_of(self.manifest(name)) for name in names}

    def manifest(self, name: str) -> bytes:
        status, body = self.ask(
            "GET", f"{REPOSITORY}/manifests/{name}", release_image.INDEX
        )
        expect(status == 200, f"The registry answered {status} about {name}.")
        return body

    def make(
        self, version: str, commit: str = FIRST
    ) -> tuple[Release, list[SavedImage]]:
        """Build and save an image for each kind of computer. Each one is different."""
        release = Release(version, commit)
        self.count += 1
        source = self.folder / f"source-{self.count}"
        source.mkdir()
        (source / "Dockerfile").write_text(
            f"FROM scratch\nLABEL {self.label}\nCOPY made-up /\n", encoding="utf-8"
        )
        digests = {}
        saved = self.folder / f"saved-{self.count}"
        for platform, name in PLATFORMS.items():
            (source / "made-up").write_text(f"{self.count} {name}\n", encoding="utf-8")
            image = release_image.build(source, platform, release)
            digests[name] = release_image.save(
                image, saved / name, platform, release
            ).digest
        return release, release_image.load_both(saved, digests, release)

    def publish(self, release: Release, images: Sequence[SavedImage]) -> None:
        registry = rehearsal_registry(self.front.address, self.front.password)
        release_image.publish(release, images, registry)

    def fails(
        self,
        advice: str,
        release: Release,
        images: Sequence[SavedImage],
        rule: Rule = lambda *_: None,
    ) -> None:
        """Require the step to fail with this advice for the owner."""
        self.front.rule = rule
        try:
            self.publish(release, images)
        except ReleaseError as error:
            expect(str(error).startswith(advice), f"It failed with: {error}")
            expect(self.front.password not in str(error), "It showed the password.")
        else:
            raise CheckFailed("It should have failed.")
        finally:
            self.front.rule = lambda *_: None

    def run(self) -> None:
        with self.step("start an empty registry"):
            self.start()
            expect(self.tags() == {}, "The registry isn't empty.")
        candidate, candidate_images = self.make("0.9.0-rc.1")
        self.fail_before_tagging(candidate, candidate_images)
        with self.step("F6, F7, N4: the first package is private until the owner acts"):
            self.front.public = False
            self.fails(release_image.PRIVATE, candidate, candidate_images)
            first = self.tags()
            expect(set(first) == {"0.9.0-rc.1"}, "A prerelease made another tag.")
            self.front.public = True
            self.publish(candidate, candidate_images)
            expect(self.tags() == first, "The rerun changed something.")
        with self.step("F7: the first normal release creates latest"):
            old, old_images = self.make("0.9.0")
            self.publish(old, old_images)
            tags = self.tags()
            expect(tags["latest"] == tags["0.9.0"], "latest isn't 0.9.0.")
        with self.step("F6, F7: a second one moves it, and leaves the first unchanged"):
            new, new_images = self.make("0.10.0")
            self.publish(new, new_images)
            now = self.tags()
            expect(now["latest"] == now["0.10.0"], "latest isn't 0.10.0.")
            expect(now["0.9.0"] == tags["0.9.0"], "0.9.0 has changed.")
        with self.step("F7: an older release and a prerelease leave latest alone"):
            self.publish(*self.make("0.9.1"))
            self.publish(*self.make("0.12.0-rc.1"))
            later = self.tags()
            expect({"0.9.1", "0.12.0-rc.1"} <= set(later), "One wasn't published.")
            expect(later["latest"] == now["0.10.0"], "latest moved.")
        with self.step("F6: the same version from another commit is refused"):
            advice = "This version is already published from another commit"
            self.fails(advice, *self.make("0.10.0", SECOND))
            expect(self.tags() == later, "Something changed.")
        with self.step("F6: a rerun with images built again changes nothing"):
            _, again = self.make("0.10.0")
            changed = {image.digest for image in again}
            expect(
                not changed & {image.digest for image in new_images},
                "The images built again are the same, so this proves nothing.",
            )
            self.publish(new, again)
            expect(self.tags() == later, "Something changed.")
        self.fail_after_tagging(later)
        with self.step(
            "N8: what's published is what was saved, and Docker can pull it"
        ):
            self.compare(new, new_images)

    def fail_before_tagging(
        self, release: Release, images: Sequence[SavedImage]
    ) -> None:
        version = f"/manifests/{release.version}"
        second = images[1].digest
        index = release_image.digest_of(release_image.make_index(release, images))
        looks = 0

        def second_look(method: str, path: str) -> Fault | None:
            nonlocal looks
            looks += method == "GET" and path.endswith(version)
            return Fault(503) if looks > 1 and path.endswith(version) else None

        def when(asked: str, end: str, fault: Fault) -> Rule:
            return lambda method, path: (
                fault if method == asked and path.endswith(end) else None
            )

        refused = release_image.UPLOAD_REFUSED
        stopped = release_image.UPLOAD_STOPPED
        unclear = release_image.VERSION_UNCLEAR
        cases = [
            ("the upload is refused", refused, when("POST", "/uploads/", denied())),
            ("the second image fails", stopped, when("PUT", second, Fault(500))),
            ("the list of both fails", stopped, when("PUT", index, Fault(500))),
            ("the second look fails", unclear, second_look),
        ]
        for name, fault in {
            "says no": denied(),
            "asks for a password": denied(401, "UNAUTHORIZED"),
            "is too busy": denied(429, "TOOMANYREQUESTS"),
            "is broken": Fault(503),
            "sends it elsewhere": Fault(302),
            "gives another reason": denied(404),
            "gives no reason": Fault(404, b"not here"),
            "gives something else": Fault(200, b"[]"),
        }.items():
            cases.append((f"the registry {name}", unclear, when("GET", version, fault)))
        for name, advice, rule in cases:
            with self.step(f"F6: nothing is tagged when {name}"):
                self.fails(advice, release, images, rule)
                expect(self.tags() == {}, "Something was tagged.")

    def fail_after_tagging(self, before: dict[str, str]) -> None:
        with self.step("F9: latest stays when one kind of computer is missing"):
            release, images = self.make("0.11.0")
            self.fails("The image for one kind of computer", release, images[:1])
            shutil.rmtree(next(iter(images[1].files.values())).parent)
            digests = {"amd64": images[0].digest, "arm64": images[1].digest}
            folder = next(iter(images[0].files.values())).parents[1]
            try:
                release_image.load_both(folder, digests, release)
            except ReleaseError as error:
                print(f"Refused: {error}")
            else:
                raise CheckFailed("It read an image that isn't there.")
            expect(self.tags() == before, "Something changed.")
        with self.step("F9: latest stays when the registry is stopped"):
            release, images = self.make("0.11.0")
            docker("stop", self.project)
            self.fails(release_image.UPLOAD_STOPPED, release, images)
            docker("start", self.project)
            self.wait()
            expect(self.tags() == before, "Something changed.")
        with self.step("F9, N4: latest stays when an image can't be pulled"):
            layer = list(images[1].files)[-1]
            self.fails(
                release_image.PULL_STOPPED,
                release,
                images,
                lambda method, path: (
                    Fault(500) if method == "GET" and path.endswith(layer) else None
                ),
            )
            now = self.tags()
            expect(now.pop("0.11.0", ""), "The version isn't there.")
            expect(now == before, "Something else changed.")
        with self.step("F7: latest stays when the answer about it isn't clear"):
            self.fails(
                release_image.LATEST_UNCLEAR,
                release,
                images,
                lambda _, path: denied() if path.endswith("/latest") else None,
            )
            expect(self.tags()["latest"] == before["latest"], "latest moved.")
        with self.step("F6: a version that GitHub didn't confirm isn't written again"):
            release, images = self.make("0.12.0")
            self.fails(
                release_image.TAG_UNCLEAR,
                release,
                images,
                lambda method, path: (
                    Fault(500, after=True)
                    if method == "PUT" and path.endswith("/0.12.0")
                    else None
                ),
            )
            now = self.tags()
            expect("0.12.0" in now, "The version isn't there.")
            expect(now["latest"] == before["latest"], "latest moved.")
            self.publish(release, self.make("0.12.0")[1])
            expect(self.tags() == {**now, "latest": now["0.12.0"]}, "It's wrong.")

    def compare(self, release: Release, images: Sequence[SavedImage]) -> None:
        """Compare hashes, then pull with Docker itself, and compare every layer again."""
        published = release_image.read_index(self.manifest(release.version))
        saved = {image.platform: image.digest for image in images}
        expect(published.images == saved, "The published images are different.")
        for image in images:
            expect(self.manifest_of(image) == image.manifest, "An image is different.")
        # An empty folder has no password in it, but it also loses which Docker is chosen.
        template = "{{.Endpoints.docker.Host}}"
        signed_out = {
            "DOCKER_CONFIG": str(self.folder / "empty"),
            "DOCKER_HOST": docker("context", "inspect", "--format", template),
            "DOCKER_CONTEXT": "",
        }
        (self.folder / "empty").mkdir()
        self.remove_images()
        for image in images:
            name = f"127.0.0.1:{self.port}/{REPOSITORY}@{image.digest}"
            docker(
                *["pull", "--quiet", "--platform", image.platform, name], env=signed_out
            )
            found = docker("image", "inspect", "--format", "{{.Id}}", name)
            target = self.folder / "pulled" / PLATFORMS[image.platform]
            again = release_image.save(found, target, image.platform, release)
            expect(again.digest == image.digest, "Docker pulled something else.")
            print(f"Docker pulled {image.platform}: {again.digest}")

    def manifest_of(self, image: SavedImage) -> bytes:
        status, body = self.ask(
            "GET", f"{REPOSITORY}/manifests/{image.digest}", release_image.MANIFEST
        )
        expect(status == 200, f"The registry answered {status} about an image.")
        return body

    def remove_images(self) -> None:
        """Remove the made-up images by their label."""
        empty = 0
        for _ in range(20):
            listed = docker(
                *["image", "ls", "--all", "--quiet", "--no-trunc"],
                *["--filter", f"label={self.label}"],
            ).split()
            for image in set(listed):
                try:
                    docker("image", "rm", "--force", image)
                except CheckFailed:
                    # Docker may have removed it with another one. The next look decides.
                    pass
            empty = 0 if listed else empty + 1
            if empty == 2:
                return
            time.sleep(0.5)
        raise CheckFailed(f"An image with the label {self.label} is left.")

    def clean(self) -> None:
        if hasattr(self, "front"):
            self.front.shutdown()
            self.front.server_close()
        try:
            remove_labelled(self.label)
        finally:
            self.remove_images()


def main(arguments: Sequence[str]) -> int:
    if arguments:
        print("Use: python scripts/rehearse_release.py", file=sys.stderr)
        return 2
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, stop)
    folder = Path(tempfile.mkdtemp(prefix="wellspent-rehearsal-"))
    rehearsal = Rehearsal(folder)
    result = 1
    try:
        rehearsal.run()
        result = 0
    except Stopped as error:
        print(f"Stopped by {error} during: {rehearsal.step_name}", file=sys.stderr)
    except Exception as error:  # noqa: BLE001
        print(f"FAIL: {rehearsal.step_name}\n{error}", file=sys.stderr)
    finally:
        # Nothing may interrupt this part, or it would leave things behind.
        for number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(number, signal.SIG_IGN)
        try:
            rehearsal.clean()
        except (CheckFailed, subprocess.SubprocessError) as error:
            print(f"FAIL: cleaning up\n{error}", file=sys.stderr)
            result = 1
        shutil.rmtree(folder)
    if result == 0:
        print("\nThe release steps work.")
    return result


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

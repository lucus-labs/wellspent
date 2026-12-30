"""The release rules, and what publishing does with an unclear answer. The rehearsal, which CI
has to run, tries the same steps with a real registry."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import subprocess
import tarfile
import urllib.request
from collections.abc import Callable
from email.message import Message
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from scripts import rehearse_release, release_image
from scripts.check_app_image import CheckFailed
from scripts.release_image import Answer, Registry, Release, ReleaseError, SavedImage

ROOT = Path(__file__).resolve().parents[2]
RUNS_IT = "python scripts/rehearse_release.py"
ADDRESS = "http://127.0.0.1:1"
COMMIT = "a" * 40


# The rules


def git(folder: Path, *arguments: str) -> str:
    person = ["-c", "user.name=Riley Example", "-c", "user.email=riley@example.com"]
    return subprocess.run(
        ["git", *person, "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
        + [*arguments],
        cwd=folder,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """A clone whose main has one commit, with a Compose file that names 0.1.0."""
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    file = tmp_path / release_image.COMPOSE_FILE
    file.parent.mkdir()
    file.write_text((ROOT / release_image.COMPOSE_FILE).read_text())
    set_version(tmp_path, "0.1.0")
    return tmp_path


def set_version(folder: Path, version: str) -> None:
    file = folder / release_image.COMPOSE_FILE
    now = release_image.compose_version(folder)
    file.write_text(file.read_text().replace(f":-{now}}}", f":-{version}}}"))
    git(folder, "add", ".")
    git(folder, "commit", "--quiet", "--allow-empty", "--message", version)
    git(folder, "update-ref", "refs/remotes/origin/main", "HEAD")


def check(folder: Path, tag: str, prerelease: str = "false") -> Release:
    commit = git(folder, "rev-parse", "HEAD")
    return release_image.check_release(folder, tag, commit, prerelease)


@pytest.mark.parametrize("kind", [[], ["--annotate", "--message", "A release"]])
def test_a_release_that_follows_every_rule_is_accepted(
    repository: Path, kind: list[str]
) -> None:
    git(repository, "tag", *kind, "0.1.0")
    release = check(repository, "0.1.0")
    assert release == Release("0.1.0", git(repository, "rev-parse", "HEAD"))
    assert not release.is_prerelease


def test_a_prerelease_can_differ_from_the_compose_file(repository: Path) -> None:
    git(repository, "tag", "0.2.0-rc.1")
    assert check(repository, "0.2.0-rc.1", "true").is_prerelease


@pytest.mark.parametrize(
    "tag",
    ["0.1.0", "10.20.30", "0.1.0-rc.1", "1.0.0-0", "1.0.0-a-b.c1", "1.0.0-0a"],
)
def test_complete_versions_are_accepted(tag: str) -> None:
    assert release_image.is_version(tag)


@pytest.mark.parametrize(
    "tag",
    [
        *["", "latest", "main", "v0.1.0", "V0.1.0", "0.1", "0.1.0.0", "1"],
        *["00.1.0", "0.01.0", "0.1.0-", "0.1.0-01", "0.1.0-a..b", "0.1.0-a_b"],
        *["0.1.0+build", "0.1.0-rc.1+build", " 0.1.0", "0.1.0 ", "0.1.0\n"],
        *["0.1.0\n0.2.0", "٠.١.٠", "0.1.0-é", f"0.1.0-{'a' * 128}"],
        *["0.1.0;id", "0.1.0-$(id)", "0.1.0-`id`", "0.1.0-a|id", "0.1.0-a&&id"],
        *["0.1.0-${HOME}", "--upload-pack=id", "../0.1.0", "0.1.0/../x", "0.1.0'"],
    ],
)
def test_other_tags_are_refused_before_anything_uses_them(
    tag: str, repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(release_image, "git", lambda *_: pytest.fail("Git ran"))
    with pytest.raises(ReleaseError, match="complete version"):
        release_image.check_release(repository, tag, COMMIT, "false")


def test_a_commit_that_is_not_on_main_is_refused(repository: Path) -> None:
    git(repository, "checkout", "--quiet", "-b", "other")
    git(repository, "commit", "--quiet", "--allow-empty", "--message", "Not on main")
    git(repository, "tag", "0.1.0")
    with pytest.raises(ReleaseError, match="isn't on main"):
        check(repository, "0.1.0")

    # Without main's history, it can't tell, so it says no.
    git(repository, "update-ref", "-d", "refs/remotes/origin/main")
    with pytest.raises(ReleaseError, match="isn't on main"):
        check(repository, "0.1.0")


def test_an_older_commit_on_main_is_accepted(repository: Path) -> None:
    git(repository, "tag", "0.1.0")
    commit = git(repository, "rev-parse", "HEAD")
    set_version(repository, "0.2.0")
    git(repository, "checkout", "--quiet", "0.1.0")
    assert check(repository, "0.1.0").commit == commit


def test_only_the_commit_that_started_the_run_is_accepted(repository: Path) -> None:
    first = git(repository, "rev-parse", "HEAD")
    with pytest.raises(ReleaseError, match="doesn't point to the commit"):
        check(repository, "0.1.0")  # There's no tag at all.
    git(repository, "tag", "0.1.0")
    git(repository, "branch", "0.1.0", "HEAD")
    git(repository, "commit", "--quiet", "--allow-empty", "--message", "Later")
    git(repository, "update-ref", "refs/remotes/origin/main", "HEAD")
    # The tag stayed behind.
    with pytest.raises(ReleaseError, match="doesn't point to the commit"):
        check(repository, "0.1.0")
    # The tag is right, but the files are from a later commit.
    with pytest.raises(ReleaseError, match="files here aren't from"):
        release_image.check_release(repository, "0.1.0", first, "false")
    for commit in ("", "HEAD", "main", first[:12], first.upper() + "\n"):
        with pytest.raises(ReleaseError, match="which commit"):
            release_image.check_release(repository, "0.1.0", commit, "false")


@pytest.mark.parametrize(
    ("tag", "prerelease", "message"),
    [
        ("0.1.0", "true", "prerelease box"),
        ("0.1.0-rc.1", "false", "prerelease box"),
        ("0.1.0", "", "whether this is a prerelease"),
        ("0.1.0", "True", "whether this is a prerelease"),
    ],
)
def test_the_prerelease_box_has_to_match(
    repository: Path, tag: str, prerelease: str, message: str
) -> None:
    git(repository, "tag", tag)
    with pytest.raises(ReleaseError, match=message):
        check(repository, tag, prerelease)


def test_a_normal_release_needs_its_version_in_the_compose_file(
    repository: Path,
) -> None:
    git(repository, "tag", "0.2.0")
    with pytest.raises(ReleaseError, match="names another version"):
        check(repository, "0.2.0")

    file = repository / release_image.COMPOSE_FILE
    file.write_text(file.read_text().replace("ghcr.io/", "example.com/"))
    with pytest.raises(ReleaseError, match="as expected"):
        check(repository, "0.2.0")


def test_the_real_compose_file_names_a_normal_version() -> None:
    version = release_image.compose_version(ROOT)
    assert release_image.is_version(version) and "-" not in version


def test_versions_are_compared_as_numbers() -> None:
    order = ["0.9.0", "0.9.1", "0.10.0", "1.0.0", "2.0.0", "10.0.0"]
    assert sorted(order, key=release_image.version_numbers) == order


# Saving and reading images


def tar_of(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, content in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return buffer.getvalue()


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def docker_archive(
    release: Release,
    platform: str,
    newer: bool,
    text: bytes = b"made up",
    **changed: bytes,
) -> tuple[str, bytes]:
    """Return an image's ID and what "docker save" gives, for either of Docker's stores."""
    layer = tar_of({"file": text})
    system, architecture = platform.split("/")
    config = json.dumps(
        {
            "os": system,
            "architecture": architecture,
            "config": {"Labels": release.labels()},
            "rootfs": {"type": "layers", "diff_ids": [f"sha256:{sha(layer)}"]},
        }
    ).encode()
    kept = changed.get("layer", gzip.compress(layer) if newer else layer)
    files = {f"blobs/sha256/{sha(config)}": changed.get("config", config)}
    files["blobs/sha256/layer"] = kept
    image = sha(config)
    if newer:
        manifest = json.dumps(
            {"config": {"digest": f"sha256:{sha(config)}"}, "layers": []}
        ).encode()
        image = sha(manifest)
        files[f"blobs/sha256/{image}"] = manifest
    listed = {
        "Config": f"blobs/sha256/{sha(config)}",
        "Layers": ["blobs/sha256/layer"],
    }
    files["manifest.json"] = json.dumps([listed]).encode()
    return f"sha256:{image}", tar_of(files)


def use_archive(monkeypatch: pytest.MonkeyPatch, content: bytes) -> None:
    def docker(*arguments: str) -> str:
        assert arguments[:2] == ("save", "--output")
        Path(arguments[2]).write_bytes(content)
        return ""

    monkeypatch.setattr(release_image, "docker", docker)


@pytest.mark.parametrize("newer", [False, True])
def test_both_of_dockers_image_stores_give_the_image_that_was_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, newer: bool
) -> None:
    release = Release("0.1.0", COMMIT)
    image, content = docker_archive(release, "linux/arm64", newer)
    use_archive(monkeypatch, content)
    first = release_image.save(image, tmp_path / "one", "linux/arm64", release)
    second = release_image.save(image, tmp_path / "two", "linux/arm64", release)
    assert first.digest == second.digest
    assert first.digest == release_image.digest_of(first.manifest)

    for problem, platform, other in (
        ("another kind of computer", "linux/amd64", release),
        ("another release", "linux/arm64", Release("0.1.0", "b" * 40)),
        ("another release", "linux/arm64", Release("0.1.1", COMMIT)),
    ):
        with pytest.raises(ReleaseError, match=problem):
            release_image.load(tmp_path / "one", first.digest, platform, other)


@pytest.mark.parametrize("newer", [False, True])
@pytest.mark.parametrize("part", ["config", "layer"])
def test_an_archive_with_another_image_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, newer: bool, part: str
) -> None:
    release = Release("0.1.0", COMMIT)
    changed = {part: tar_of({"file": b"changed"}) if part == "layer" else b"{}"}
    image, content = docker_archive(release, "linux/amd64", newer, **changed)
    use_archive(monkeypatch, content)
    with pytest.raises(ReleaseError):
        release_image.save(image, tmp_path / "saved", "linux/amd64", release)
    with pytest.raises(ReleaseError, match="by its ID"):
        release_image.save("a-name", tmp_path / "other", "linux/amd64", release)


@pytest.fixture
def make(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., list[SavedImage]]:
    def images(release: Release, text: bytes = b"made up") -> list[SavedImage]:
        folder = tmp_path / f"{release.version}-{release.commit[:4]}-{sha(text)[:8]}"
        saved = []
        for platform, name in release_image.PLATFORMS.items():
            image, content = docker_archive(release, platform, False, text)
            use_archive(monkeypatch, content)
            saved.append(release_image.save(image, folder / name, platform, release))
        return saved

    return images


def test_a_changed_file_is_never_published(
    make: Callable[..., list[SavedImage]],
) -> None:
    release = Release("0.1.0", COMMIT)
    images = make(release)
    folder = next(iter(images[0].files.values())).parents[1]
    digests = {"amd64": images[0].digest, "arm64": images[1].digest}
    assert release_image.load_both(folder, digests, release) == images

    swapped = {"amd64": images[1].digest, "arm64": images[0].digest}
    for wrong in (swapped, {}, {"amd64": images[0].digest}, {**digests, "arm64": ""}):
        with pytest.raises(ReleaseError, match="missing or has changed"):
            release_image.load_both(folder, wrong, release)
    for path in [*images[1].files.values(), folder / "arm64" / "manifest.json"]:
        whole = path.read_bytes()
        path.write_bytes(whole[:-1] + b"!")
        with pytest.raises(ReleaseError, match="missing or has changed"):
            release_image.load_both(folder, digests, release)
        path.write_bytes(whole)


# Publishing


class Memory(Registry):
    """A registry in memory. A test can change what it answers."""

    def __init__(self, public: bool = True, password: str = "made-up") -> None:
        super().__init__(ADDRESS, "made-up-user", password)
        self.store: dict[str, bytes] = {}
        self.tags: dict[str, bytes] = {}
        self.public = public
        self.wrong: Callable[[str, str], Answer | None] = lambda *_: None
        self.written: list[str] = []

    def without_signing_in(self) -> Registry:
        reader = Memory(self.public, "")
        reader.store, reader.tags, reader.wrong = self.store, self.tags, self.wrong
        return reader

    def open(self, request: urllib.request.Request, what: str) -> Answer:
        method, name = request.get_method(), request.full_url.rpartition("/")[2]
        if name.startswith("token?"):
            allowed = self.password or self.public
            return answer(200, {"token": "made-up-token"}) if allowed else said(403)
        if wrong := self.wrong(method, name):
            return wrong
        if method == "POST":
            return answer(202, {}, Location="/v2/upload/somewhere")
        if "digest=" in name:
            return answer(201, {})
        if method == "PUT":
            assert isinstance(request.data, bytes)
            self.written.append(name)
            self.store[release_image.digest_of(request.data)] = request.data
            if not name.startswith("sha256:"):
                self.tags[name] = request.data
            return answer(201, {})
        found = self.store.get(name) or self.tags.get(name)
        return Answer(200, Message(), found) if found else said(404, "MANIFEST_UNKNOWN")

    def upload(self, digest: str, path: Path) -> None:
        super().upload(digest, path)
        self.store[digest] = path.read_bytes()

    def download(self, digest: str, size: int, keep: bool = False) -> bytes:
        assert len(self.store[digest]) == size
        return self.store[digest]


def answer(status: int, body: object, **headers: str) -> Answer:
    named = Message()
    for name, value in headers.items():
        named[name] = value
    return Answer(status, named, json.dumps(body).encode())


def said(status: int, code: str = "DENIED") -> Answer:
    return answer(status, {"errors": [{"code": code}]})


UNCLEAR = [
    said(401, "UNAUTHORIZED"),
    said(403),
    said(404),
    said(429, "MANIFEST_UNKNOWN"),
    said(500, "MANIFEST_UNKNOWN"),
    answer(404, {}),
    answer(404, {"errors": [{"code": "MANIFEST_UNKNOWN"}, {"code": "DENIED"}]}),
    answer(404, {"errors": "MANIFEST_UNKNOWN"}),
    answer(200, {}),
    answer(200, []),
    answer(302, {}, Location="https://example.com/"),
]


@pytest.mark.parametrize("unclear", UNCLEAR)
def test_an_unclear_answer_about_the_version_stops_the_release(
    make: Callable[..., list[SavedImage]], unclear: Answer
) -> None:
    """F6. Only a clear "not found" means that the version is free."""
    release, registry = Release("0.1.0", COMMIT), Memory()
    images = make(release)
    registry.wrong = lambda method, name: (
        unclear if method == "GET" and name == "0.1.0" else None
    )
    with pytest.raises(ReleaseError, match="about the version isn't clear"):
        release_image.publish(release, images, registry)
    assert registry.tags == {}


@pytest.mark.parametrize("unclear", UNCLEAR)
def test_an_unclear_answer_about_latest_leaves_it(
    make: Callable[..., list[SavedImage]], unclear: Answer
) -> None:
    """F7."""
    old, new, registry = Release("0.1.0", COMMIT), Release("0.2.0", COMMIT), Memory()
    release_image.publish(old, make(old), registry)
    before = registry.tags["latest"]
    registry.wrong = lambda method, name: (
        unclear if method == "GET" and name == "latest" else None
    )
    with pytest.raises(ReleaseError, match="about latest isn't clear"):
        release_image.publish(new, make(new), registry)
    assert registry.tags["latest"] == before == registry.tags["0.1.0"]


@pytest.mark.parametrize("lost", ["annotations", "manifests"])
def test_latest_that_is_not_what_the_workflow_makes_is_left(
    make: Callable[..., list[SavedImage]], lost: str
) -> None:
    release, registry = Release("0.1.0", COMMIT), Memory()
    older = Release("0.0.9", COMMIT)
    index = json.loads(release_image.make_index(older, make(older)))
    index[lost] = {} if lost == "annotations" else index[lost][:1]
    odd = json.dumps(index).encode()
    registry.tags["latest"] = odd
    with pytest.raises(ReleaseError, match="about latest isn't clear"):
        release_image.publish(release, make(release), registry)
    assert registry.tags["latest"] == odd


def test_a_version_that_appears_in_between_is_never_replaced(
    make: Callable[..., list[SavedImage]],
) -> None:
    """F6. The registry itself would let it be replaced."""
    release, other = Release("0.1.0", COMMIT), Release("0.1.0", "b" * 40)
    registry = Memory()
    images, theirs = make(release), release_image.make_index(other, make(other))

    def appear(method: str, name: str) -> None:
        if name == release_image.digest_of(release_image.make_index(release, images)):
            registry.tags["0.1.0"] = theirs

    registry.wrong = appear
    with pytest.raises(ReleaseError, match="from another commit"):
        release_image.publish(release, images, registry)
    assert registry.tags == {"0.1.0": theirs}


def test_a_private_package_leaves_latest_and_works_once_it_is_public(
    make: Callable[..., list[SavedImage]],
) -> None:
    """N4 and F6."""
    release, registry = Release("0.1.0", COMMIT), Memory(public=False)
    with pytest.raises(ReleaseError, match="make it public"):
        release_image.publish(release, make(release), registry)
    assert set(registry.tags) == {"0.1.0"}

    before, registry.public = registry.tags["0.1.0"], True
    registry.written.clear()
    release_image.publish(release, make(release, b"built again"), registry)
    # The version isn't even written again, and latest is what's published.
    assert "0.1.0" not in registry.written
    assert registry.tags == {"0.1.0": before, "latest": before}


# What it may reach


@pytest.mark.parametrize(
    "address",
    [
        *["https://ghcr.io/", "https://ghcr.io.example.com", "http://ghcr.io"],
        *["https://example.com", "http://localhost:5000", "http://127.0.0.1"],
        *["http://127.0.0.1:5000@example.com", "http://127.0.0.1:5000\n", ""],
    ],
)
def test_another_registry_is_refused(address: str) -> None:
    with pytest.raises(ValueError, match="Only GitHub's registry"):
        Registry(address)


def test_the_rehearsal_cannot_use_githubs_registry() -> None:
    with pytest.raises(CheckFailed, match="isn't on this computer"):
        rehearse_release.rehearsal_registry(release_image.GITHUB_REGISTRY, "made-up")


WORKFLOW = {
    "GITHUB_ACTIONS": "true",
    "GITHUB_REPOSITORY": "lucus-labs/wellspent",
    "GITHUB_EVENT_NAME": "release",
    "GITHUB_REF": "refs/tags/0.1.0",
    "GITHUB_TOKEN": "made-up",
}


def test_only_the_release_workflow_gets_the_real_registry() -> None:
    release = Release("0.1.0", COMMIT)
    registry = release_image.github_registry(WORKFLOW, release)
    assert registry.address == "https://ghcr.io"
    for name in WORKFLOW:
        for value in ("", "other"):
            if (name, value) == ("GITHUB_TOKEN", "other"):
                continue
            with pytest.raises(ReleaseError, match="Only the release workflow"):
                release_image.github_registry({**WORKFLOW, name: value}, release)


def test_the_token_is_never_sent_on_or_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = Registry(ADDRESS, "made-up-user", "made-up-password")
    registry.token, registry.asked = "made-up-token", release_image.time.monotonic()
    request = registry.sign(urllib.request.Request(f"{ADDRESS}/v2/"))
    # Only these are repeated when a download is sent to another address.
    assert "Authorization" not in request.headers
    assert request.unredirected_hdrs["Authorization"] == "Bearer made-up-token"

    for place in ("https://example.com/upload", "//example.com/upload", ""):
        monkeypatch.setattr(
            registry, "open", lambda *_, place=place: answer(202, {}, Location=place)
        )
        with pytest.raises(release_image.RegistryError, match="somewhere else"):
            registry.upload(f"sha256:{'0' * 64}", Path("/nowhere"))
    monkeypatch.setattr(
        registry,
        "open",
        lambda *_: answer(403, {"errors": [{"code": "made-up-token"}]}),
    )
    with pytest.raises(release_image.RegistryError) as error:
        registry.find("0.1.0")
    assert "made-up" not in str(error.value)


# The workflows


def test_the_release_checks_what_it_publishes() -> None:
    """N1 and N8. The ID from the build, and nothing else, goes to the check and the save."""
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    jobs = yaml.safe_load(text)["jobs"]
    built, checked, saved = (step for step in jobs["build"]["steps"] if "run" in step)
    image = "${{ steps.build.outputs.image }}"
    assert built["id"] == "build"
    assert checked["env"] == saved["env"] == {"IMAGE": image}
    assert checked["run"] == 'python scripts/check_app_image.py "$IMAGE"'
    assert saved["run"].startswith("python scripts/release_image.py save ")
    computers = jobs["build"]["strategy"]["matrix"]["include"]
    assert {item["platform"]: item["computer"] for item in computers} == {
        "linux/amd64": "ubuntu-latest",
        "linux/arm64": "ubuntu-24.04-arm",
    }
    assert set(jobs["publish"]["needs"]) == {"check", "build"}
    given = [step for step in jobs["publish"]["steps"] if "secrets." in str(step)]
    assert given == [jobs["publish"]["steps"][-1]]
    for job in jobs.values():
        for step in (job, *job["steps"]):
            assert not {"if", "continue-on-error"} & set(step)


def runs_the_rehearsal(job: dict[str, Any]) -> bool:
    """Say whether the job runs it, and fails if it does."""
    if {"if", "continue-on-error", "needs"} & set(job):
        return False
    return any(
        step.get("run", "").strip() == RUNS_IT
        and not {"if", "continue-on-error", "shell"} & set(step)
        for step in job["steps"]
    )


def test_ci_runs_the_rehearsal_and_can_fail() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    jobs = yaml.safe_load(text)["jobs"].values()
    [job] = [job for job in jobs if job["name"] == "Build container images"]
    assert runs_the_rehearsal(job)

    # The same check must notice each way of losing the script or its result.
    [step] = [step for step in job["steps"] if RUNS_IT in step.get("run", "")]
    whole = dict(step)
    for change in (
        {"run": "true"},
        {"run": f"{RUNS_IT} || true"},
        {"run": f"{RUNS_IT}; true"},
        {"continue-on-error": True},
        {"if": "failure()"},
        {"shell": "bash {0} || true"},
    ):
        step.update(change)
        assert not runs_the_rehearsal(job), change
        step.clear()
        step.update(whole)
    for lost in ({"continue-on-error": True}, {"if": "false"}, {"needs": "other"}):
        assert not runs_the_rehearsal({**job, **lost}), lost

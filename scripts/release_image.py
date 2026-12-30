"""Build and publish the app image for a release. Only release.yml publishes for real.

    check                        refuse the release unless it follows every rule
    build <platform>             build the image, without a name
    save <platform> <image> <folder>    save the exact image that was checked
    publish <folder>             upload both saved images, and move "latest"

An image is saved as the files a registry stores: its layers, its settings, and a manifest that
lists each of those by its hash. So the hash of the manifest identifies every byte. That's what
the build jobs report, what the publishing job compares, and what the registry lists.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from email.message import Message
from pathlib import Path
from typing import IO, Any, NamedTuple
from urllib.parse import urlencode, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = Path("deploy/docker-compose.release.yml")
REPOSITORY = "lucus-labs/wellspent"
SOURCE = f"https://github.com/{REPOSITORY}"
GITHUB_REGISTRY = "https://ghcr.io"
# Each kind of computer, and the name its image has in release.yml.
PLATFORMS = {"linux/amd64": "amd64", "linux/arm64": "arm64"}

NUMBER = "(?:0|[1-9][0-9]*)"
SUFFIX = f"(?:{NUMBER}|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
VERSION = re.compile(
    rf"({NUMBER})\.({NUMBER})\.({NUMBER})(?:-{SUFFIX}(?:\.{SUFFIX})*)?"
)
LONGEST_TAG = 128
COMMIT = re.compile("[0-9a-f]{40}")
DIGEST = re.compile("sha256:[0-9a-f]{64}")
# GitHub's registry, or one on this computer for the rehearsal. Nothing else.
ADDRESS = re.compile(r"https://ghcr\.io|http://127\.0\.0\.1:[0-9]{1,5}")

INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
LAYER = "application/vnd.oci.image.layer.v1.tar+gzip"
LABEL = "org.opencontainers.image"
BLOCK = 1024 * 1024
LARGEST_ANSWER = 4 * BLOCK

# What the owner does next. docs/development.md explains each one.
UPLOAD_REFUSED = (
    "GitHub refused the upload. This attempt tagged nothing. If a package named wellspent already "
    "exists, give this repository write access in the package's settings. Then re-run the "
    "failed job."
)
UPLOAD_STOPPED = (
    "The upload didn't finish. This attempt tagged nothing. Re-run the failed job."
)
VERSION_UNCLEAR = (
    "The answer about the version isn't clear. This attempt tagged nothing. Re-run the failed job. If "
    "it happens again, the workflow needs a fix before the next normal release."
)
TAG_UNCLEAR = (
    "GitHub didn't confirm the version, so it may or may not be published. Re-run the failed "
    "job, which checks that first."
)
PRIVATE = (
    "It can't pull the image without signing in, so latest wasn't moved. If the package is "
    "private, make it public in its settings, which can't be undone. Then re-run the failed "
    "job."
)
PULL_STOPPED = (
    "The version is published, but pulling it without signing in failed, so latest wasn't "
    "moved. Re-run the failed job."
)
LATEST_UNCLEAR = (
    "The version is published, but the answer about latest isn't clear, so it wasn't moved. "
    "Re-run the failed job. If it happens again, the workflow needs a fix."
)
LATEST_UNCONFIRMED = (
    "The version is published, but GitHub didn't confirm that latest moved. Re-run the failed "
    "job."
)


class ReleaseError(Exception):
    """Stops the release. Its text says what the owner does next."""


class RegistryError(Exception):
    """An answer that isn't the expected one. Its text never has a token."""

    def __init__(self, what: str, status: int = 0) -> None:
        super().__init__(what)
        self.status = status


def expect(condition: object, message: str) -> None:
    if not condition:
        raise ReleaseError(message)


def digest_of(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def read_object(content: bytes) -> dict[str, Any]:
    """Read a JSON object, or return an empty one if it isn't one."""
    try:
        value = json.loads(content)
    except (ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


# The release's rules


@dataclass(frozen=True)
class Release:
    version: str
    commit: str

    @property
    def is_prerelease(self) -> bool:
        return "-" in self.version

    def labels(self) -> dict[str, str]:
        """What an image and a published version say about themselves."""
        return {
            f"{LABEL}.source": SOURCE,
            f"{LABEL}.revision": self.commit,
            f"{LABEL}.version": self.version,
        }


def is_version(text: str) -> bool:
    return len(text) <= LONGEST_TAG and VERSION.fullmatch(text) is not None


def version_numbers(version: str) -> tuple[int, int, int]:
    """Compare these, not the text: 0.10.0 is newer than 0.9.0."""
    match = VERSION.fullmatch(version)
    if not match:
        raise ValueError("Not a version")
    return int(match[1]), int(match[2]), int(match[3])


def git(root: Path, *arguments: str) -> str | None:
    """Return what Git says, or None if it fails."""
    result = subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True, check=False
    )
    return None if result.returncode else result.stdout.strip()


def compose_version(root: Path) -> str:
    """Return the version that the published Compose file uses by default."""
    text = (root / COMPOSE_FILE).read_text(encoding="utf-8")
    images = re.findall(r"(?m)^ *image: *(.*wellspent.*)$", text)
    start, end = f"ghcr.io/{REPOSITORY}:${{WELLSPENT_VERSION:-", "}"
    expect(
        len(images) == 1 and images[0].startswith(start) and images[0].endswith(end),
        f"{COMPOSE_FILE} doesn't name Wellspent's image as expected.",
    )
    return str(images[0].removeprefix(start).removesuffix(end))


def check_release(root: Path, tag: str, commit: str, prerelease: str) -> Release:
    """Refuse a release that breaks a rule. The tag is checked before anything uses it."""
    expect(
        is_version(tag),
        "The tag isn't a complete version, such as 0.1.0 or 0.1.0-rc.1, with no v.",
    )
    release = Release(tag, commit)
    expect(COMMIT.fullmatch(commit), "The run doesn't say which commit started it.")
    expect(
        prerelease in ("true", "false"),
        "The run doesn't say whether this is a prerelease.",
    )
    expect(
        (prerelease == "true") == release.is_prerelease,
        "GitHub's prerelease box has to be ticked for a version with a suffix, such as "
        "0.1.0-rc.1, and only for one.",
    )
    # An annotated tag is an object of its own, so this asks for the commit it names.
    expect(
        git(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
        == commit,
        "The tag doesn't point to the commit that started this run.",
    )
    expect(
        git(root, "rev-parse", "--verify", "--quiet", "HEAD") == commit,
        "The files here aren't from the commit that started this run.",
    )
    main = "refs/remotes/origin/main"
    expect(
        git(root, "merge-base", "--is-ancestor", commit, main) is not None,
        "The tag's commit isn't on main.",
    )
    if not release.is_prerelease:
        named = compose_version(root)
        expect(
            named == tag,
            f"{COMPOSE_FILE} names another version. Change it to this one first.",
        )
    return release


# The image


@dataclass(frozen=True)
class SavedImage:
    platform: str
    digest: str
    manifest: bytes
    files: Mapping[str, Path]


def docker(*arguments: str) -> str:
    result = subprocess.run(
        ["docker", *arguments], capture_output=True, text=True, check=False
    )
    expect(
        result.returncode == 0, f"docker {arguments[0]} failed: {result.stderr.strip()}"
    )
    return result.stdout.strip()


def build(folder: Path, platform: str, release: Release) -> str:
    """Build the image and return its ID. A name could move to another image, but an ID can't."""
    labels = [
        part
        for name, value in release.labels().items()
        for part in ("--label", f"{name}={value}")
    ]
    with tempfile.TemporaryDirectory() as temporary:
        file = Path(temporary) / "id"
        # Without a provenance record, which would be a second thing under the same ID.
        docker(
            *["build", "--quiet", "--load", "--pull", "--provenance=false"],
            *["--platform", platform, *labels, "--iidfile", str(file), str(folder)],
        )
        image = file.read_text(encoding="utf-8").strip()
    expect(DIGEST.fullmatch(image), "Docker didn't say which image it built.")
    return image


def read_blocks(source: IO[bytes] | gzip.GzipFile) -> Iterator[bytes]:
    while block := source.read(BLOCK):
        yield block


def hash_file(source: IO[bytes] | gzip.GzipFile) -> str:
    found = hashlib.sha256()
    for block in read_blocks(source):
        found.update(block)
    return f"sha256:{found.hexdigest()}"


def member(archive: tarfile.TarFile, name: str) -> IO[bytes]:
    try:
        source = archive.extractfile(name)
    except KeyError:
        source = None
    if source is None:
        raise ReleaseError("Docker's copy of the image has a part missing.")
    return source


def save_layer(
    archive: tarfile.TarFile, name: str, contents: object, folder: Path
) -> dict[str, Any]:
    """Save one layer, compressed, after checking that it has the contents the image lists."""
    with member(archive, name) as source:
        compressed = source.read(2) == b"\x1f\x8b"
        source.seek(0)
        with gzip.open(source) if compressed else member(archive, name) as plain:
            expect(
                hash_file(plain) == contents,
                "A layer isn't the one that the checked image lists.",
            )
    path = folder / "layer"
    with member(archive, name) as source, path.open("wb") as target:
        if compressed:
            shutil.copyfileobj(source, target, BLOCK)
        else:
            # No time or name in it, so the same layer gives the same bytes.
            with gzip.GzipFile("", "wb", 6, target, mtime=0) as output:
                shutil.copyfileobj(source, output, BLOCK)
    with path.open("rb") as saved:
        digest = hash_file(saved)
    size = path.stat().st_size
    path.rename(folder / digest.removeprefix("sha256:"))
    return {"mediaType": LAYER, "digest": digest, "size": size}


def save(image: str, folder: Path, platform: str, release: Release) -> SavedImage:
    """Save the image with this ID, and prove that it's the one with this ID.

    What the ID is depends on how Docker stores images. In its older store, it's the hash of the
    image's settings. In the containerd store, it's the hash of a manifest, which names those
    settings by their hash. Either way, the settings list the hash of each layer's contents. So
    this follows the ID to the settings and to every layer, and checks each hash.
    """
    expect(DIGEST.fullmatch(image), "Name the image by its ID.")
    folder.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as temporary:
        file = Path(temporary) / "image.tar"
        docker("save", "--output", str(file), image)
        with tarfile.open(file) as archive:
            with member(archive, "manifest.json") as source:
                listed = json.load(source)
            expect(len(listed) == 1, "Docker saved more than one image.")
            with member(archive, listed[0]["Config"]) as source:
                config = source.read()
            if digest_of(config) != image:
                named = f"blobs/sha256/{image.removeprefix('sha256:')}"
                with member(archive, named) as source:
                    kept = source.read()
                config_name = read_object(kept).get("config", {}).get("digest")
                expect(
                    digest_of(kept) == image and config_name == digest_of(config),
                    "Docker saved another image than the one that was checked.",
                )
            contents = json.loads(config)["rootfs"]["diff_ids"]
            names = listed[0]["Layers"]
            expect(len(names) == len(contents), "Docker's copy has a layer missing.")
            layers = [
                save_layer(archive, name, content, folder)
                for name, content in zip(names, contents, strict=True)
            ]
    (folder / digest_of(config).removeprefix("sha256:")).write_bytes(config)
    manifest = {
        "schemaVersion": 2,
        "mediaType": MANIFEST,
        "config": {
            "mediaType": CONFIG,
            "digest": digest_of(config),
            "size": len(config),
        },
        "layers": layers,
    }
    text = json.dumps(manifest, indent=2).encode()
    (folder / "manifest.json").write_bytes(text)
    return load(folder, digest_of(text), platform, release)


def parts_of(manifest: bytes) -> list[tuple[str, int]]:
    """List the hash and size of an image's settings, then of each layer."""
    content = read_object(manifest)
    layers = content.get("layers")
    parts = [content.get("config"), *(layers if isinstance(layers, list) else [None])]
    found = []
    for part in parts:
        digest, size = (
            (part.get("digest"), part.get("size"))
            if isinstance(part, dict)
            else (None, None)
        )
        if (
            not isinstance(digest, str)
            or not DIGEST.fullmatch(digest)
            or type(size) is not int
        ):
            raise ValueError("The image's manifest isn't complete.")
        found.append((digest, size))
    return found


def check_config(config: bytes, platform: str, release: Release) -> None:
    """Require the right kind of computer, version and commit."""
    content = read_object(config)
    found = f"{content.get('os')}/{content.get('architecture')}"
    if found != platform:
        raise ValueError(f"The image for {platform} is for another kind of computer.")
    settings = content.get("config")
    labels = settings.get("Labels") if isinstance(settings, dict) else None
    wanted = release.labels().items()
    if not isinstance(labels, dict) or not wanted <= labels.items():
        raise ValueError(f"The image for {platform} is from another release.")


def load(folder: Path, digest: str, platform: str, release: Release) -> SavedImage:
    """Read a saved image, and require every byte to be the one that was checked."""
    missing = (
        f"The checked image for {platform} is missing or has changed. This attempt tagged nothing. "
        "Re-run all the jobs, not only the failed one."
    )
    expect(DIGEST.fullmatch(digest), missing)
    try:
        manifest = (folder / "manifest.json").read_bytes()
        expect(digest_of(manifest) == digest, missing)
        parts = parts_of(manifest)
        files = {}
        for name, size in parts:
            files[name] = folder / name.removeprefix("sha256:")
            with files[name].open("rb") as source:
                expect(files[name].stat().st_size == size, missing)
                expect(hash_file(source) == name, missing)
        check_config(files[parts[0][0]].read_bytes(), platform, release)
    except OSError:
        raise ReleaseError(missing) from None
    except ValueError as error:
        raise ReleaseError(str(error)) from None
    return SavedImage(platform, digest, manifest, files)


def load_both(
    folder: Path, digests: Mapping[str, str], release: Release
) -> list[SavedImage]:
    """Read the image for each kind of computer. Each has a folder and a hash of its own."""
    return [
        load(folder / name, digests.get(name, ""), platform, release)
        for platform, name in PLATFORMS.items()
    ]


# The registry


class Answer(NamedTuple):
    status: int
    headers: Message
    body: bytes


class Tagged(NamedTuple):
    digest: str
    body: bytes


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: object, **__: object) -> None:
        return None


class Registry:
    """The few requests that publishing needs. Without a password, it never signs in."""

    def __init__(self, address: str, user: str = "", password: str = "") -> None:
        if not ADDRESS.fullmatch(address):
            raise ValueError(
                "Only GitHub's registry or one on this computer is allowed."
            )
        self.address = address
        self.images = f"{address}/v2/{REPOSITORY}"
        self.user, self.password = user, password
        self.token, self.asked = "", 0.0
        # Not through a proxy from the environment.
        direct = urllib.request.ProxyHandler({})
        self.direct = urllib.request.build_opener(direct, NoRedirects())
        self.following = urllib.request.build_opener(direct)

    def without_signing_in(self) -> Registry:
        return Registry(self.address)

    def open(self, request: urllib.request.Request, what: str) -> Answer:
        request.add_header("User-Agent", "wellspent-release")
        try:
            try:
                with self.direct.open(request, timeout=300) as answer:
                    body = answer.read(LARGEST_ANSWER + 1)
                    result = Answer(answer.status, answer.headers, body)
            except urllib.error.HTTPError as error:
                with error:
                    body = error.read(LARGEST_ANSWER + 1)
                    result = Answer(error.code, error.headers, body)
        except (OSError, http.client.HTTPException) as error:
            raise RegistryError(
                f"no answer to {what}: {type(error).__name__}"
            ) from None
        if len(result.body) > LARGEST_ANSWER:
            raise RegistryError(f"the answer to {what} is too long")
        return result

    def sign(self, request: urllib.request.Request) -> urllib.request.Request:
        """Add the registry's own token. Asking for one is also how to read without an account."""
        if not self.token or time.monotonic() - self.asked > 30:
            actions = "pull,push" if self.password else "pull"
            scope = f"repository:{REPOSITORY}:{actions}"
            host = urlsplit(self.address).netloc
            query = urlencode({"service": host, "scope": scope})
            ask = urllib.request.Request(f"{self.address}/token?{query}")
            if self.password:
                pair = f"{self.user}:{self.password}".encode()
                basic = base64.b64encode(pair).decode()
                ask.add_unredirected_header("Authorization", f"Basic {basic}")
            asked = time.monotonic()
            answer = self.open(ask, "a request for a token")
            token = read_object(answer.body).get("token")
            if answer.status != 200 or not isinstance(token, str) or not token:
                raise unexpected(answer, "a request for a token")
            self.token, self.asked = token, asked
        # Never sent on to another address.
        request.add_unredirected_header("Authorization", f"Bearer {self.token}")
        return request

    def ask(
        self,
        method: str,
        url: str,
        what: str,
        data: bytes | IO[bytes] | None = None,
        **headers: str,
    ) -> Answer:
        named = {name.replace("_", "-"): value for name, value in headers.items()}
        request = urllib.request.Request(url, data, named, method=method)
        return self.open(self.sign(request), what)

    def find(self, reference: str) -> Tagged | None:
        """Return what a tag or hash refers to, or None only if it clearly doesn't exist."""
        what = f"a request for {reference}"
        url = f"{self.images}/manifests/{reference}"
        answer = self.ask("GET", url, what, Accept=f"{INDEX}, {MANIFEST}")
        if answer.status == 404 and error_codes(answer) in (
            ["MANIFEST_UNKNOWN"],
            ["NAME_UNKNOWN"],
        ):
            return None
        if answer.status != 200:
            raise unexpected(answer, what)
        found = Tagged(digest_of(answer.body), answer.body)
        said = answer.headers.get("Docker-Content-Digest", found.digest)
        wanted = reference if DIGEST.fullmatch(reference) else found.digest
        if not said == wanted == found.digest:
            raise RegistryError(f"the answer to {what} doesn't match its hash")
        return found

    def put(self, reference: str, body: bytes, kind: str) -> None:
        what = f"saving {reference}"
        url = f"{self.images}/manifests/{reference}"
        answer = self.ask("PUT", url, what, body, Content_Type=kind)
        if answer.status != 201:
            raise unexpected(answer, what)

    def upload(self, digest: str, path: Path) -> None:
        what = "an upload"
        answer = self.ask("POST", f"{self.images}/blobs/uploads/", what, b"")
        if answer.status != 202:
            raise unexpected(answer, what)
        url = urljoin(self.address, answer.headers.get("Location", ""))
        # The token goes with it, so it can't be somewhere else.
        if urlsplit(url)[:2] != urlsplit(self.address)[:2] or urlsplit(url).path == "":
            raise RegistryError("the registry sent an upload somewhere else")
        url += ("&" if urlsplit(url).query else "?") + urlencode({"digest": digest})
        with path.open("rb") as source:
            answer = self.ask(
                "PUT",
                url,
                what,
                source,
                Content_Type="application/octet-stream",
                Content_Length=str(path.stat().st_size),
            )
        if answer.status != 201:
            raise unexpected(answer, what)

    def download(self, digest: str, size: int, keep: bool = False) -> bytes:
        """Download a part and check its hash. GitHub keeps parts at another address."""
        what = "a download"
        request = self.sign(urllib.request.Request(f"{self.images}/blobs/{digest}"))
        found, length, kept = hashlib.sha256(), 0, b""
        try:
            with self.following.open(request, timeout=300) as answer:
                for block in read_blocks(answer):
                    found.update(block)
                    length += len(block)
                    if length > size:
                        break
                    kept += block if keep else b""
        except urllib.error.HTTPError as error:
            with error:
                raise RegistryError(
                    f"{what} was answered with {error.code}", error.code
                ) from None
        except (OSError, http.client.HTTPException) as error:
            raise RegistryError(
                f"no answer to {what}: {type(error).__name__}"
            ) from None
        if length != size or f"sha256:{found.hexdigest()}" != digest:
            raise RegistryError(f"{what} doesn't match its hash")
        return kept


def error_codes(answer: Answer) -> list[str]:
    """Return the registry's own names for what went wrong."""
    errors = read_object(answer.body).get("errors")
    codes = [
        error.get("code") if isinstance(error, dict) else None
        for error in (errors if isinstance(errors, list) else [])
    ]
    # Anything else isn't safe to print.
    return [
        code if isinstance(code, str) and re.fullmatch("[A-Z_]{1,40}", code) else "?"
        for code in codes
    ]


def unexpected(answer: Answer, what: str) -> RegistryError:
    codes = ", ".join(error_codes(answer)[:3])
    said = f"{answer.status} {codes}".strip()
    return RegistryError(f"{what} was answered with {said}", answer.status)


# Publishing


class Published(NamedTuple):
    release: Release
    images: Mapping[str, str]


def make_index(release: Release, images: Sequence[SavedImage]) -> bytes:
    """List both images under one version, with the version and commit they came from."""
    listed = [
        {
            "mediaType": MANIFEST,
            "digest": image.digest,
            "size": len(image.manifest),
            "platform": dict(
                zip(("os", "architecture"), image.platform.split("/"), strict=True)
            ),
        }
        for image in images
    ]
    index = {
        "schemaVersion": 2,
        "mediaType": INDEX,
        "manifests": listed,
        "annotations": release.labels(),
    }
    return json.dumps(index, indent=2).encode()


def read_index(body: bytes) -> Published:
    """Read what make_index wrote. Anything else is an unclear answer."""
    index = read_object(body)
    notes = index.get("annotations")
    notes = notes if isinstance(notes, dict) else {}
    version, commit = (notes.get(f"{LABEL}.{name}") for name in ("version", "revision"))
    listed = index.get("manifests")
    images: dict[str, str] = {}
    for item in listed if isinstance(listed, list) else []:
        platform = item.get("platform") if isinstance(item, dict) else None
        if isinstance(platform, dict):
            name = f"{platform.get('os')}/{platform.get('architecture')}"
            images[name] = str(item.get("digest"))
    if (
        not isinstance(version, str)
        or not is_version(version)
        or not isinstance(commit, str)
        or not COMMIT.fullmatch(commit)
        or not isinstance(listed, list)
        or len(listed) != len(PLATFORMS)
        or set(images) != set(PLATFORMS)
        or not all(DIGEST.fullmatch(digest) for digest in images.values())
    ):
        raise RegistryError("what's published there can't be read")
    return Published(Release(version, commit), images)


@contextmanager
def advice(unclear: str, refused: str = "") -> Iterator[None]:
    """Turn a registry's answer into what the owner does next."""
    try:
        yield
    except RegistryError as error:
        text = refused if refused and error.status in (401, 403) else unclear
        raise ReleaseError(f"{text} ({error})") from None


def is_published(registry: Registry, release: Release) -> bool:
    """Say whether the version is there from this commit. Stop if it's from another."""
    with advice(VERSION_UNCLEAR):
        found = registry.find(release.version)
        if found is None:
            return False
        known = read_index(found.body).release
        if known.version != release.version:
            raise RegistryError("it says that it's another version")
    expect(
        known.commit == release.commit,
        "This version is already published from another commit, and a published version "
        "never changes. This attempt tagged nothing. Publish a release with a new version.",
    )
    return True


def pull(registry: Registry, release: Release) -> Tagged:
    """Download everything that the version refers to, and check it."""
    found = registry.find(release.version)
    if found is None:
        raise RegistryError("the version isn't there", 404)
    published = read_index(found.body)
    if published.release != release:
        raise RegistryError("the version is from another release")
    for platform, digest in published.images.items():
        image = registry.find(digest)
        if image is None:
            raise RegistryError(f"the image for {platform} isn't there")
        try:
            (config, size), *layers = parts_of(image.body)
            check_config(registry.download(config, size, True), platform, release)
        except ValueError as error:
            raise RegistryError(str(error)) from None
        for layer, size in layers:
            registry.download(layer, size)
        print(f"Pulled {platform} without signing in: {digest}", flush=True)
    return found


def move_latest(
    registry: Registry, reader: Registry, release: Release, version: Tagged
) -> None:
    """Move "latest" to this version if it's newer than the one it has."""
    with advice(LATEST_UNCLEAR):
        now = registry.find("latest")
        if now and now.digest != version.digest:
            known = read_index(now.body).release
            if known.is_prerelease or known.version == release.version:
                raise RegistryError("latest isn't what this workflow would have made")
            if version_numbers(known.version) > version_numbers(release.version):
                print(f"latest stays at {known.version}, which is newer.", flush=True)
                return
    with advice(LATEST_UNCONFIRMED):
        if not now or now.digest != version.digest:
            registry.put("latest", version.body, INDEX)
        read_back = reader.find("latest")
        if read_back is None or read_back.digest != version.digest:
            raise RegistryError("latest is something else")
    print(f"latest is {release.version}.", flush=True)


def publish(release: Release, images: Sequence[SavedImage], registry: Registry) -> None:
    """Follow the steps in order, and stop at the first that fails."""
    expect(
        [image.platform for image in images] == list(PLATFORMS),
        "The image for one kind of computer is missing. This attempt tagged nothing.",
    )
    with advice(UPLOAD_STOPPED, UPLOAD_REFUSED):
        for image in images:
            for digest, path in image.files.items():
                registry.upload(digest, path)
            registry.put(image.digest, image.manifest, MANIFEST)
            print(f"Uploaded {image.platform}: {image.digest}", flush=True)
    index = make_index(release, images)
    if is_published(registry, release):
        print(f"{release.version} is already published from this commit.", flush=True)
    else:
        with advice(UPLOAD_STOPPED, UPLOAD_REFUSED):
            registry.put(digest_of(index), index, INDEX)
        # Again, because the registry would let this replace a version without asking.
        if not is_published(registry, release):
            with advice(TAG_UNCLEAR):
                registry.put(release.version, index, INDEX)
            print(f"Published {release.version}: {digest_of(index)}", flush=True)
    reader = registry.without_signing_in()
    try:
        version = pull(reader, release)
    except RegistryError as error:
        # A registry can also say that a private package doesn't exist.
        private = error.status in (401, 403, 404)
        text = PRIVATE if private else PULL_STOPPED
        raise ReleaseError(f"{text} ({error})") from None
    if release.is_prerelease:
        print("A prerelease never moves latest.", flush=True)
    else:
        move_latest(registry, reader, release, version)


# The commands


def github_registry(settings: Mapping[str, str], release: Release) -> Registry:
    """Return the real registry, but only to the release workflow."""
    wanted = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": REPOSITORY,
        "GITHUB_EVENT_NAME": "release",
        "GITHUB_REF": f"refs/tags/{release.version}",
    }
    token = settings.get("GITHUB_TOKEN", "")
    expect(
        token and all(settings.get(name) == value for name, value in wanted.items()),
        "Only the release workflow can publish. Use rehearse_release.py to try the steps.",
    )
    return Registry(GITHUB_REGISTRY, settings.get("GITHUB_ACTOR", "github"), token)


def set_output(settings: Mapping[str, str], name: str, value: str) -> None:
    """Pass a value to the workflow's next steps."""
    print(f"{name}={value}", flush=True)
    if file := settings.get("GITHUB_OUTPUT"):
        with open(file, "a", encoding="utf-8") as output:
            output.write(f"{name}={value}\n")


def run(arguments: Sequence[str], settings: Mapping[str, str], root: Path) -> None:
    release = check_release(
        root,
        settings.get("TAG", ""),
        settings.get("GITHUB_SHA", ""),
        settings.get("PRERELEASE", ""),
    )
    match arguments:
        case ["check"]:
            print(f"{release.version} can be published from {release.commit}.")
        case ["build", platform] if platform in PLATFORMS:
            expect(
                git(root, "status", "--porcelain") == "",
                "Some files here aren't from the release's commit.",
            )
            set_output(settings, "image", build(root, platform, release))
        case ["save", platform, image, folder] if platform in PLATFORMS:
            saved = save(image, Path(folder), platform, release)
            set_output(settings, PLATFORMS[platform], saved.digest)
        case ["publish", folder]:
            registry = github_registry(settings, release)
            digests = {
                name: settings.get(f"{name.upper()}_IMAGE", "")
                for name in PLATFORMS.values()
            }
            publish(release, load_both(Path(folder), digests, release), registry)
        case _:
            raise ReleaseError("Use: release_image.py check|build|save|publish ...")


def main(arguments: Sequence[str]) -> int:
    try:
        run(arguments, os.environ, ROOT)
    except ReleaseError as error:
        # GitHub shows this form at the top of the run, so it has to stay on one line.
        start = "::error::" if os.environ.get("GITHUB_ACTIONS") == "true" else "FAIL: "
        print(start + " ".join(str(error).split()), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

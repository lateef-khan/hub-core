"""Install framework apps into the bench's Python environment, the one way every ERP image does it.

Each app's packages come from its own `pyproject.toml`. Every package already in the environment keeps its
version, and no requirement may break it, except for the packages on `package-overrides.toml`: each takes the
version the apps pin with ==, or else keeps the image's, whatever other packages ask for. Then the result is
checked against those lists, and any mismatch stops the build. Hub Core's `docs/erp-app/python-packages.md`.

    env/bin/python install_apps.py apps/<app> [apps/<app> ...]
"""

import argparse
import importlib
import importlib.metadata
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

import tomllib
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

OVERRIDES = Path(__file__).with_name("package-overrides.toml")


class Package(NamedTuple):
    version: str
    requires: tuple[str, ...] = ()
    editable: bool = False


def read_overrides(path: Path) -> tuple[dict[str, str], list[str]]:
    """Return each override's package and its reason, and a problem for each entry with no reason."""
    overrides = {}
    problems = []

    for name, entry in tomllib.loads(path.read_text()).items():
        reason = entry.get("reason") if isinstance(entry, dict) else None
        if not isinstance(reason, str) or not reason.strip():
            problems.append(
                f"{path.name}: {name} has no reason. Say why the image needs a version the framework does not allow."
            )
            continue

        overrides[canonicalize_name(name)] = reason.strip()

    return overrides, problems


def app_requirements(app: Path) -> list[Requirement]:
    project = tomllib.loads((app / "pyproject.toml").read_text()).get("project", {})
    return [Requirement(line) for line in project.get("dependencies", [])]


def override_versions(
    overrides: dict[str, str], apps: dict[str, list[Requirement]], before: dict[str, Package]
) -> tuple[dict[str, str], list[str]]:
    """Return the version each override takes: the one the apps pin with ==, or else the one the image has."""
    pins = {}
    problems = []

    for name in overrides:
        versions = {
            spec.version
            for requirements in apps.values()
            for requirement in requirements
            if canonicalize_name(requirement.name) == name
            for spec in requirement.specifier
            if spec.operator == "=="
        }

        if len(versions) == 1:
            pins[name] = versions.pop()
        elif versions:
            problems.append(f"The apps pin {name} at more than one version: {', '.join(sorted(versions))}.")
        elif name in before:
            pins[name] = before[name].version
        else:
            problems.append(
                f"{name} is on {OVERRIDES.name}, but no app pins it with == and the image does not have it."
            )

    return pins, problems


def installed() -> dict[str, Package]:
    importlib.invalidate_caches()
    packages = {}

    for dist in importlib.metadata.distributions():
        direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
        packages[canonicalize_name(dist.metadata["Name"])] = Package(
            version=dist.version,
            requires=tuple(dist.requires or ()),
            editable=direct_url.get("dir_info", {}).get("editable", False),
        )

    return packages


def clashes(packages: dict[str, Package]) -> set[tuple[str, str, str]]:
    """Return (package, requirement, installed version) for each requirement the installed version breaks."""
    found = set()

    for name, package in packages.items():
        for line in package.requires:
            try:
                requirement = Requirement(line)
            except InvalidRequirement:
                continue

            if requirement.marker and not requirement.marker.evaluate({"extra": ""}):
                continue

            needed = packages.get(canonicalize_name(requirement.name))
            if needed and not requirement.specifier.contains(needed.version, prereleases=True):
                found.add((name, str(requirement), needed.version))

    return found


def problems(
    before: dict[str, Package], after: dict[str, Package], pins: dict[str, str], overrides: dict[str, str]
) -> list[str]:
    """Return how the environment after the install breaks the lists, given what it held before."""
    found = []

    for name, package in sorted(before.items()):
        now = after.get(name)
        if name not in pins and (now is None or now.version != package.version):
            found.append(
                f"{name} {package.version}, the framework's version, is {now.version if now else 'gone'} now. "
                f"Only a package on {OVERRIDES.name} may change."
            )

    for name, pin in sorted(pins.items()):
        now = after.get(name)
        if now is None or now.version != pin:
            found.append(f"{name} is {now.version if now else 'not installed'}, but the apps pin {pin}.")

    for package, requirement, version in sorted(clashes(after) - clashes(before)):
        if canonicalize_name(Requirement(requirement).name) not in overrides:
            found.append(f"{package} {after[package].version} needs {requirement}, but {version} is installed.")

    return found


def unneeded(after: dict[str, Package], pins: dict[str, str]) -> list[str]:
    """Return each override that every installed package allows, so this image does not need it."""
    still_needed = {canonicalize_name(Requirement(requirement).name) for _, requirement, _ in clashes(after)}
    return sorted(set(pins) - still_needed)


def install(apps: list[Path], before: dict[str, Package], pins: dict[str, str]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        constraints = Path(folder, "constraints.txt")
        constraints.write_text(
            "".join(
                f"{name}=={package.version}\n"
                for name, package in sorted(before.items())
                if not package.editable and name not in pins
            )
        )
        overrides = Path(folder, "overrides.txt")
        overrides.write_text("".join(f"{name}=={pin}\n" for name, pin in sorted(pins.items())))

        editables = [arg for app in apps for arg in ("--editable", str(app))]
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--python",
                sys.executable,
                "--no-cache",
                "--compile-bytecode",
                "--constraint",
                str(constraints),
                "--override",
                str(overrides),
                *editables,
            ],
            check=True,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("apps", nargs="+", type=Path, help="an app's folder, the one with its pyproject.toml")
    parser.add_argument("--overrides", type=Path, default=OVERRIDES)
    parser.add_argument(
        "--fail-unneeded",
        action="store_true",
        help="stop when an override is not needed, so Hub Core's own list stays short",
    )
    args = parser.parse_args(argv)

    overrides, found = read_overrides(args.overrides)
    before = installed()
    pins, pin_problems = override_versions(overrides, {app.name: app_requirements(app) for app in args.apps}, before)
    found += pin_problems
    spare = []
    if not found:
        install(args.apps, before, pins)
        after = installed()
        found = problems(before, after, pins, overrides)
        spare = unneeded(after, pins)
        if args.fail_unneeded:
            found += [
                f"Every installed package allows {name} {pins[name]} now, so it needs no override. "
                f"Delete it from {OVERRIDES.name}."
                for name in spare
            ]

    for problem in found:
        print(f"install_apps: {problem}", file=sys.stderr)
    if found:
        return 1

    for name, pin in sorted(pins.items()):
        if name in spare:
            print(f"install_apps: {name} {pin} needs no override here: every installed package allows it.")
        else:
            print(f"install_apps: {name} {pin}, over the framework's version: {overrides[name]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

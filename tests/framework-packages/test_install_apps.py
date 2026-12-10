"""The checks of the ops kit's app install recipe, `hub/erpnext/install_apps.py`, on the package sets of a real build.

The framework image at Frappe 16.54 (with ERPNext v16.50) held the `before` packages below, and installing the S3 app
and hub_erp with duckdb and python-dateutil on the override list gave `after`. The image already broke the framework's
own python-dateutil pin.
"""

import importlib.util
from pathlib import Path

import pytest
from packaging.requirements import Requirement

KIT = next(Path(__file__).parents[2].glob("template/hub/*erpnext*"))
spec = importlib.util.spec_from_file_location("install_apps", KIT / "install_apps.py")
install_apps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install_apps)
Package = install_apps.Package

FRAMEWORK = Package("16.54.0", ("duckdb~=1.4.3", "python-dateutil~=2.9.0.post0", "pydantic~=2.12.5"), editable=True)
HUB_ERP = Package("0.0.0", ("duckdb==2.0.1", "pybreaker==1.4.1"), editable=True)
BEFORE = {
    "frappe": FRAMEWORK,
    "duckdb": Package("1.4.5"),
    "python-dateutil": Package("4.0.0"),
    "holidays": Package("0.110", ("python-dateutil<5,>=4",)),
    "pydantic": Package("2.12.5"),
    "urllib3": Package("2.8.0"),
}
AFTER = BEFORE | {
    "hub-erp": HUB_ERP,
    "duckdb": Package("2.0.1"),
    "pybreaker": Package("1.4.1"),
    "botocore": Package(
        "1.34.162", ("python-dateutil<3.0.0,>=2.1", 'urllib3!=2.2.0,<3,>=1.25.4; python_version >= "3.10"')
    ),
}
OVERRIDES = {"duckdb": "the Traces ship", "python-dateutil": "the ERP's holidays"}
PINS = {"duckdb": "2.0.1", "python-dateutil": "4.0.0"}


def test_the_build_of_hub_erp_with_duckdb_overridden_matches_the_lists():
    assert install_apps.problems(BEFORE, AFTER, PINS, OVERRIDES) == []


def test_an_override_takes_the_apps_pin_or_else_keeps_the_image_version():
    apps = {"hub_erp": [Requirement("duckdb==2.0.1")], "erpnext_s3_integration": [Requirement("boto3~=1.34.0")]}

    assert install_apps.override_versions(OVERRIDES | {"rich": "a test"}, apps, BEFORE) == (
        PINS,
        ["rich is on package-overrides.toml, but no app pins it with == and the image does not have it."],
    )


def test_a_framework_package_that_moved_stops_the_build():
    after = AFTER | {"pydantic": Package("2.13.0")}

    assert install_apps.problems(BEFORE, after, PINS, OVERRIDES) == [
        "pydantic 2.12.5, the framework's version, is 2.13.0 now. Only a package on package-overrides.toml may change.",
        "frappe 16.54.0 needs pydantic~=2.12.5, but 2.13.0 is installed.",
    ]


def test_an_app_requirement_the_install_broke_stops_the_build():
    after = AFTER | {"hub-erp": HUB_ERP._replace(requires=("duckdb==2.0.1", "pybreaker==1.5.0"))}

    assert install_apps.problems(BEFORE, after, PINS, OVERRIDES) == [
        "hub-erp 0.0.0 needs pybreaker==1.5.0, but 1.4.1 is installed."
    ]


def test_an_override_the_framework_allows_now_stops_the_build():
    framework = FRAMEWORK._replace(requires=("duckdb>=1.4.3", "python-dateutil~=2.9.0.post0"))

    assert install_apps.problems(BEFORE | {"frappe": framework}, AFTER | {"frappe": framework}, PINS, OVERRIDES) == [
        "Every installed package allows duckdb 2.0.1 now, so it needs no override. "
        "Delete it from package-overrides.toml."
    ]


@pytest.mark.parametrize("entry", ["[duckdb]\n", '[duckdb]\nreason = " "\n', 'duckdb = "2.0.1"\n'])
def test_an_override_with_no_reason_stops_the_build(tmp_path, entry):
    overrides = tmp_path / "package-overrides.toml"
    overrides.write_text(entry)

    assert install_apps.read_overrides(overrides) == (
        {},
        [
            "package-overrides.toml: duckdb has no reason. "
            "Say why the image needs a version the framework does not allow."
        ],
    )


def test_the_kit_override_list_gives_every_entry_a_reason():
    _, found = install_apps.read_overrides(install_apps.OVERRIDES)

    assert found == []

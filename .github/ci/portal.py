"""Use the Common Bench runner for independent fresh and upgrade tests."""

import json
import os
from pathlib import Path
import sys

from bench_tests import Bench, dependency_order
from common_bench import SETTINGS, verify_disposable_environment
from workflow_acceptance import CATALOG, check_report, run_browser

APP = "dinext_portal"
COMMON = "dinext_common"
PREVIOUS = "a01b8fe7d659f5f1514e72b25016fd9915cc4a22"
CANDIDATES = {
    "dinext_projects": "c15907c69d1acd850425d6254792d40a43f2e479",
    "dinext_timesheets": "2d904727d682fa86efc21570956290fc31c3b920",
    "project_workload_assignment": "f878e0348ac5c1e5caffe34be7fea61a767f5e71",
}
SOURCE = Path.cwd()
WORK = Path(os.environ["RUNNER_TEMP"])
REPORTS = WORK / "portal-tests"


def verify_site(bench, phase):
    bench.run(
        bench.path / "env/bin/python", Path(__file__).with_name("site_contract.py").resolve(),
        phase, WORK / "legacy.json", cwd=bench.path / "sites",
    )


def finish_fixture_jobs(bench):
    # A Role Profile fixture queues update_all_users and holds a document
    # lock until that action completes. Each CI runner has a private Redis.
    verify_disposable_environment()
    bench.run("bench", "worker", "--queue", "default", "--burst")


def adopt(bench, order):
    # Only the original Common checkout owns the module during legacy installation.
    apps = bench.path / "sites/apps.txt"
    original = apps.read_text()
    apps.write_text("".join(line for line in original.splitlines(keepends=True) if line.strip() != APP))
    bench.install([name for name in order if name != APP])
    bench.site("migrate")
    finish_fixture_jobs(bench)
    verify_site(bench, "legacy")
    checkout = bench.path / "apps" / COMMON
    bench.run("git", "fetch", "--depth=1", CATALOG[COMMON]["repository"], os.environ["COMMON_SHA"], cwd=checkout)
    bench.run("git", "checkout", "--detach", "FETCH_HEAD", cwd=checkout)
    apps.write_text(original)
    bench.site("clear-cache")
    bench.site("install-app", APP, "--force")
    bench.site("migrate")
    finish_fixture_jobs(bench)


def main(phase):
    verify_disposable_environment()
    REPORTS.mkdir()
    config = json.loads((SOURCE / ".github/dinext-ci.json").read_text())
    CATALOG[APP] = {"dependencies": [COMMON]}
    CATALOG[COMMON]["ci_sha"] = PREVIOUS if phase == "upgrade" else os.environ["COMMON_SHA"]
    if phase == "minimal":
        CATALOG[COMMON]["test_dependencies"] = []
    else:
        for app, revision in CANDIDATES.items():
            CATALOG[app]["ci_sha"] = revision
        config["post_install"] = ["project_workload_assignment", "dinext_project_tasks_gantt", "dinext_goals"]
    order = dependency_order(CATALOG, config)
    bench = Bench(WORK / "dinext-test-bench", WORK / "dinext-ci-inputs")
    bench.prepare_sources(SOURCE, APP, CATALOG, order, settings=SETTINGS)
    bench.new_site()
    if phase == "upgrade":
        adopt(bench, order)
    else:
        bench.install(order)
    bench.finish_setup()
    if phase == "upgrade":
        finish_fixture_jobs(bench)
    verify_site(bench, phase)
    if phase == "minimal":
        return
    bench.seed_unit_site()
    if phase == "unit":
        report = REPORTS / "portal.xml"
        bench.site("run-tests", "--app", APP, "--skip-test-records", f"--junit-xml-output={report}")
        check_report(report)
    elif phase == "upgrade":
        specs = sorted(file.name for file in (SOURCE / "cypress/integration").glob("*.js"))
        if not specs:
            raise RuntimeError("No portal browser scenarios")
        run_browser(bench.path, APP, REPORTS, selected=specs)


if __name__ == "__main__":
    main(sys.argv[1])

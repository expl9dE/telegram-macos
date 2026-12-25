from pathlib import Path
import hashlib
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

package = Path("packages/PlatformServices")
resources = Path("call-check")
targets = ["WindowsCaptureDevicesTests", "WindowsRegistryCaptureSourceTests"]
probe = "CallRoleProbeTests"


def verify(report, expected):
    root = ET.parse(report).getroot()
    cases = root.findall(".//testcase")
    actual = sorted((t.get("classname").split(".")[-1], t.get("name")) for t in cases)
    if actual != sorted(expected) or not cases or any(t.tag in ("error", "failure", "skipped") for t in root.iter()):
        raise RuntimeError(f"Unexpected test results: {actual}")
    print(report, len(actual), "passed", actual, flush=True)


def names():
    folder = package / "Tests/PlatformWindowsTests"
    items = [(suite, name) for suite in targets for name in re.findall(
        r"^    func (test\w+)\(", (folder / f"{suite}.swift").read_text(encoding="utf-8"), re.M)]
    if len(set(items)) != 19:
        raise RuntimeError("Unexpected capture suite")
    return items


def run(folder, label, expected, fixture=False):
    report = Path(label + ".xml").resolve()
    filters = [item for name in sorted(set(t for t, _ in expected)) for item in ["--filter", name]]
    extra = ["-Xswiftc", "-DCALL_TEST_FIXTURE"] if fixture else []
    cmd = ["swift", "test", "--package-path", str(folder), "--jobs", "3", "--parallel",
           "--num-workers", "1", "--xunit-output", str(report), *filters, *extra]
    subprocess.run(cmd, check=True)
    verify(report, expected)


def prepare(folder, fixture):
    folder.mkdir()
    for part in ["Sources", "Tests"]:
        shutil.copytree(package / part, folder / part)
    manifest = (package / "Package.swift").read_text(encoding="utf-8").splitlines(True)
    kept = [line for line in manifest if not any(f'.testTarget(name: "{t}"' in line
                                                for t in ["PlatformServicesTests", "PlatformLinuxTests"])]
    if len(kept) != len(manifest) - 2:
        raise RuntimeError("Changed test manifest")
    (folder / "Package.swift").write_text("".join(kept), encoding="utf-8")
    shutil.copyfile(resources / "Probe.swift", folder / "Tests/PlatformWindowsTests/Probe.swift")
    if fixture:
        source = folder / "Sources/PlatformWindowsAudioNative/WindowsCallDevice.c"
        source.rename(source.with_name("Bridge.inc"))
        shutil.copyfile(resources / "Fixture.c", source)
    for source in (package / "Sources").rglob("*"):
        if source.is_file():
            copy = folder / source.relative_to(package)
            if fixture and source.name == "WindowsCallDevice.c":
                copy = copy.with_name("Bridge.inc")
            if copy.read_bytes() != source.read_bytes():
                raise RuntimeError(f"Changed source {source}")


def main():
    if sys.platform != "win32":
        raise RuntimeError("Windows runner required")
    for path in ["Package.swift", "Sources/PlatformWindowsAudioNative/WindowsCallDevice.c", "Sources/PlatformWindowsAudioNative/include/PlatformWindowsAudioNative.h",
                 "Sources/PlatformWindows/WindowsCaptureDevices.swift", "Sources/PlatformWindows/WindowsRegistryCaptureSource.swift",
                 "Tests/PlatformWindowsTests/WindowsRegistryCaptureSourceTests.swift"]:
        print(path, hashlib.sha256((package / path).read_bytes()).hexdigest(), flush=True)
    subprocess.run(["swift", "build", "--package-path", str(package), "--target", "PlatformWindows", "--jobs", "3"], check=True)
    expected = names()
    failed = False
    try:
        run(package, "stock", expected)
    except subprocess.CalledProcessError:
        print("Stock package tests failed. Running separate Windows target for diagnosis.", flush=True)
        failed = True
    prepare(Path("Real"), False)
    run(Path("Real"), "real", [*expected, (probe, "testNativeAdapter")])
    prepare(Path("Fixture"), True)
    run(Path("Fixture"), "fixture", [(probe, "testNativeAdapter")], True)
    if failed:
        raise RuntimeError("Stock package tests failed")


if __name__ == "__main__":
    main()

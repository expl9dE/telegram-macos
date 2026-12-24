from pathlib import Path
import argparse
import hashlib
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

PACKAGES = Path("packages")
PLAYER = PACKAGES / "LottiePlayer"
SOURCE = PLAYER / "Sources/LottiePlayer"
TEST = PLAYER / "Tests/LottiePlayerTests/PortableVideoFilterTests.swift"
PROBE = PACKAGES / "FrameCheck"
MANIFEST = '''// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "LottiePlayer",
    platforms: [.macOS(.v13)],
    dependencies: [
        .package(path: "../PlatformServices"),
        .package(path: "../MediaDecodeXPC"),
        .package(path: "../ColorPalette"),
    ],
    targets: [
        .target(name: "LottieFrameStorage"),
        .target(name: "LottiePlayer", dependencies: [
            "LottieFrameStorage", .product(name: "PlatformServices", package: "PlatformServices"),
            .product(name: "MediaDecodeXPC", package: "MediaDecodeXPC"), .product(name: "ColorPalette", package: "ColorPalette"),
        ]),
        .testTarget(name: "LottiePlayerTests", dependencies: [
            "LottiePlayer", .product(name: "MediaDecodeXPC", package: "MediaDecodeXPC"), .product(name: "ColorPalette", package: "ColorPalette"),
        ]),
    ]
)
'''
NAMES = set("""
testOddPlanesKeepLumaAndRangeWhenSaturationChanges
testTintAndSaturationAreAppliedOnceToPremultipliedBGRA
testTintConvertsVideoToBGRAWithAndWithoutAlpha
testHDRAllowsOnlyPlanarChromaAdjustment
testSampleAppliesFilterOnceAndPreservesTimeOnFallback
""".split())
REGRESSION = {"GIFTimingTests": 11, "ImageBoxBlurTests": 12, "VideoThumbnailTimingTests": 16, "LottieFrameStorageTests": 31}


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def cases(report):
    result = []
    for path in [report, report.with_name(report.stem + "-swift-testing.xml")]:
        if not path.exists():
            continue
        tree = ET.parse(path)
        for node in tree.iter():
            if node.tag in ("error", "skipped", "failure"):
                raise RuntimeError(f"Unsuccessful case in {path}")
            if node.tag in ("testsuite", "testsuites"):
                check(all(int(node.get(k, 0)) == 0 for k in ("skipped", "failures", "errors")), "Unsuccessful suite")
        result.extend((case.get("classname", ""), case.get("name", "").removesuffix("()")) for case in tree.iter("testcase"))
    check(result and len(result) == len(set(result)), f"Missing or duplicate cases for {report}")
    return result


def verify_filter(report):
    items = cases(report)
    check(len(items) == len(NAMES) == 5 and {n for c, n in items if c.split(".")[-1] == "PortableVideoFilterTests"} == NAMES, f"Unexpected tests {items}")
    print("Portable frame tests passed", sorted(items), flush=True)


def verify_samples(report):
    items = cases(report)
    expected = {"testAVideoSampleKeepsItsPictureAndMovesByTheOffset", "testAnAudioSampleKeepsItsBytes"}
    check(len(items) == 2 and {n for c, n in items if c.split(".")[-1] == "MediaDecodeSampleTests"} == expected, f"Unexpected tests {items}")
    print("MediaDecodeSampleTests passed", sorted(items), flush=True)


def prepare(windows):
    target = PROBE / "Sources/LottiePlayer"
    target.mkdir(parents=True)
    shutil.copytree(PLAYER / "Sources/LottieFrameStorage", PROBE / "Sources/LottieFrameStorage")
    for filename in ["ContentFilterVideoFrames.swift", "MediaTrackFrame.swift"]:
        shutil.copyfile(SOURCE / filename, target / filename)
    text = (SOURCE / "IsolatedVideoSource.swift").read_text(encoding="utf-8")
    imports, body = text.split("\nextension WebmExportReader", 1)
    signature = "public func isolatedMediaTrackFrame("
    check(body.count(signature) == 1, "Missing frame function")
    entry = signature + body.split(signature)[1]
    check(len(entry.splitlines()) == 7 and "frame.displaySample(" in entry, "Unexpected frame function")
    (target / "VideoSample.swift").write_text(imports + entry, encoding="utf-8")
    tests = PROBE / "Tests/LottiePlayerTests"
    tests.mkdir(parents=True)
    shutil.copyfile(TEST, tests / TEST.name)
    manifest = MANIFEST
    if windows:
        print("WINDOWS PARTIAL CHECK: isolating the frame path from the excluded MediaDecodeStream", flush=True)
        copy = PACKAGES / "FrameMedia"
        original = PACKAGES / "MediaDecodeXPC"
        copy.mkdir()
        shutil.copyfile(original / "Package.swift", copy / "Package.swift")
        shutil.copytree(original / "Sources", copy / "Sources")
        shutil.copytree(original / "Tests", copy / "Tests")
        file = copy / "Sources/MediaDecodeXPC/MediaDecodeProtocol.swift"
        print("Original", original / file.relative_to(copy), hashlib.sha256(file.read_bytes()).hexdigest(), flush=True)
        source = file.read_text(encoding="utf-8")
        start = source.index("extension MediaDecodeStream {")
        end = source.index("extension MediaDecodeVideoFrame {", start)
        check(len(source[start:end].splitlines()) == 6 and "func seek(toTimestamp" in source[start:end], "Unexpected stream declaration")
        print("Omitting the unavailable seek extension from a Windows copy", source[start:end], flush=True)
        file.write_text(source[:start] + source[end:], encoding="utf-8")
        print("Frame subset", file, hashlib.sha256(file.read_bytes()).hexdigest(), flush=True)
        manifest = manifest.replace('.package(path: "../MediaDecodeXPC")', '.package(name: "MediaDecodeXPC", path: "../FrameMedia")')
    (PROBE / "Package.swift").write_text(manifest, encoding="utf-8")
    for f in [SOURCE / "IsolatedVideoSource.swift", *target.glob("*.swift"), tests / TEST.name, PROBE / "Package.swift"]:
        print(f, hashlib.sha256(f.read_bytes()).hexdigest(), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", default="")
    args = parser.parse_args()
    windows = sys.platform == "win32"
    check(windows or sys.platform == "linux", "Unexpected OS")
    check(bool(args.prefix) != windows, "Unexpected toolchain")
    swift = shlex.split(args.prefix) + ["swift"]
    version = subprocess.check_output(swift + ["--version"], text=True)
    print(version, flush=True)
    check("Swift version 6.4.4" in version and ("windows" if windows else "linux") in version, "Toolchain mismatch")
    broken = False
    if windows:
        print("Stock MediaDecodeXPC build before any isolation", flush=True)
        build = subprocess.run(swift + ["build", "--package-path", "packages/MediaDecodeXPC", "--target", "MediaDecodeXPC", "--jobs", "3"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        broken = build.returncode != 0
        if broken:
            errors = [line for line in build.stdout.splitlines() if "error:" in line]
            print("Stock dependency did not build", *sorted(set(errors)), sep="\n", flush=True)
            check(any("MediaDecodeStream" in line for line in errors), "Unrecognised Windows build failure")
    else:
        for name in ("TelegramMedia", "TelegramMediaImages", "LottiePlayer"):
            report = Path(name + ".xml").resolve()
            subprocess.run(swift + ["test", "--package-path", str(PACKAGES / name), "--jobs", "3", "--enable-swift-testing", "--parallel", "--num-workers", "1", "--xunit-output", str(report)], check=True)
            items = cases(report)
            print("Direct package", name, len(items), "passed", flush=True)
            for suite in {"TelegramMedia": ["GIFTimingTests"], "TelegramMediaImages": ["ImageBoxBlurTests", "VideoThumbnailTimingTests"], "LottiePlayer": ["LottieFrameStorageTests"]}[name]:
                classes = {file.stem for file in (PACKAGES / name / "Tests" / suite).glob("*.swift")}
                count = sum(suite in c or c.split(".")[-1] in classes for c, n in items)
                check(count == REGRESSION[suite], f"{suite}: unexpected count {count}")
        subprocess.run([sys.executable, "-B", "tools/test-linux-parsers", *REGRESSION, "--prefix", args.prefix], check=True)
        for suite, count in REGRESSION.items():
            items = cases(Path(".build/linux-parsers") / (suite + ".xml"))
            check(len(items) == count, f"{suite}: {len(items)} cases")
            print("Registered", suite, count, "passed", flush=True)
    prepare(broken)
    report = Path("frames.xml").resolve()
    subprocess.run(swift + ["test", "--package-path", str(PROBE), "--jobs", "3", "--parallel", "--num-workers", "1", "--xunit-output", str(report)], check=True)
    verify_filter(report)
    if not windows:
        samples = Path("samples.xml").resolve()
        subprocess.run(swift + ["test", "--package-path", "packages/MediaDecodeXPC", "--filter", "MediaDecodeSampleTests", "--jobs", "3", "--parallel", "--num-workers", "1", "--xunit-output", str(samples)], check=True)
        verify_samples(samples)
    if broken:
        raise RuntimeError("The isolated tests passed but stock MediaDecodeXPC failed on Windows")


if __name__ == "__main__":
    main()

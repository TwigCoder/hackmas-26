#!/usr/bin/env python3
"""Fetches what the page needs to read photos and PDFs. Run once; safe to run again.

These are open-source packages from npm, pinned and checked. They run in the visitor's own
browser, so a photo of a letter never leaves their device. Without them Marley still works,
and reads pasted words and text files.
"""
import gzip
import hashlib
import io
import os
import sys
import tarfile
import urllib.request
from pathlib import Path

INTO = Path(__file__).resolve().parent.parent / "web" / "readers"
NPM = "https://registry.npmjs.org/"
WANT = [
    ("tesseract.js/-/tesseract.js-7.0.0.tgz", "9a93bf51c3387f945d10a24bf8b3a4bf2e45c7c7161b8242aafbaf9d3c4b606a", ["dist/tesseract.min.js", "dist/worker.min.js", "LICENSE.md>tesseract-license.txt"]),
    ("tesseract.js-core/-/tesseract.js-core-7.0.0.tgz", "ba584355515eaff877552022853c0e71f2cb70466e759d1d6940484929718ee0", ["tesseract-core-lstm.wasm.js", "tesseract-core-simd-lstm.wasm.js", "tesseract-core-relaxedsimd-lstm.wasm.js"]),
    ("@tesseract.js-data/eng/-/eng-1.0.0.tgz", "c9bddf2e2f0a214ac7918f3f4a3caf45e09ce8674fe26662ae7787ac8927f7bb", ["4.0.0_best_int/eng.traineddata.gz"]),
    ("pdfjs-dist/-/pdfjs-dist-6.5.438.tgz", "7461aefcd27c4ef0dd76f9ca5760f09466eb6b3f934432670c12132e7b3d6faa", ["legacy/build/pdf.min.mjs", "legacy/build/pdf.worker.min.mjs", "LICENSE>pdfjs-license.txt"]),
]


def main() -> int:
    stamp = hashlib.sha256(repr(WANT).encode()).hexdigest()
    if (INTO / "ready").exists() and (INTO / "ready").read_text() == stamp:
        return 0
    INTO.mkdir(parents=True, exist_ok=True)
    (INTO / "ready").unlink(missing_ok=True)
    for path, sha, files in WANT:
        print("Fetching", path.rsplit("/", 1)[1], flush=True)
        try:
            data = urllib.request.urlopen(NPM + path, timeout=120).read()
        except OSError as e:
            print(f"Couldn't fetch it ({e}). Marley will work without reading photos and PDFs.")
            return 1
        if hashlib.sha256(data).hexdigest() != sha:
            print("That package isn't the one expected, so it was not used.")
            return 1
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            for f in files:
                name, _, to = f.partition(">")
                (INTO / (to or os.path.basename(name))).write_bytes(body := tar.extractfile("package/" + name).read())
                if name.endswith("js"):  # sent squeezed, to load quickly on a phone
                    (INTO / (os.path.basename(name) + ".gz")).write_bytes(gzip.compress(body, 9))
    (INTO / "ready").write_text(stamp)
    print("Marley can read photos and PDFs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Write a local nltk cmudict corpus so g2pkk never reaches for the network.

  python scripts/make_nltk_cmudict.py
"""
import os
import zipfile

import cmudict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET_DIR = os.path.join(ROOT, "nltk_data", "corpora")
ZIP_PATH = os.path.join(TARGET_DIR, "cmudict.zip")
PLAIN_PATH = os.path.join(TARGET_DIR, "cmudict", "cmudict")


def lines():
    data = cmudict.dict()
    for word in sorted(data):
        for phones in data[word]:
            yield "%s %s" % (word.upper(), " ".join(phones))


def main():
    os.makedirs(os.path.join(TARGET_DIR, "cmudict"), exist_ok=True)
    with open(PLAIN_PATH, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(";;; generated from the cmudict package\n")
        for line in lines():
            handle.write(line + "\n")
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(PLAIN_PATH, "cmudict")
    print("wrote", ZIP_PATH, os.path.getsize(ZIP_PATH))


if __name__ == "__main__":
    main()

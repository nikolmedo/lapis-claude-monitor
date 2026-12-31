"""On-screen text, read from languages/<code>.toml. English fills any gap."""

import os
import string
import tomllib
from pathlib import Path

DEFAULT = "en"
_DIR = Path(__file__).parent / "languages"


def available():
    return sorted(path.stem for path in _DIR.glob("*.toml"))


def detect(env=os.environ):
    """The system language if there is a file for it, otherwise English."""
    locale = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG") or ""
    region = locale.split(".")[0].split("@")[0]  # pt_BR.UTF-8 -> pt_BR
    for code in (region, region.split("_")[0]):
        if code in available():
            return code
    return DEFAULT


def read(code):
    """The texts of one file as {"section.key": text}."""
    with open(_DIR / f"{code}.toml", "rb") as f:
        data = tomllib.load(f)
    texts = {}
    for key, value in data.items():
        if isinstance(value, dict):
            texts.update({f"{key}.{name}": text for name, text in value.items()})
        else:
            texts[key] = value
    return texts


def names():
    """{code: the language's own name}"""
    found = {}
    for code in available():
        try:
            found[code] = str(read(code)["name"])
        except (OSError, ValueError, KeyError):
            found[code] = code
    return found


def _shape(value):
    """What a translation must share with the English text."""
    if isinstance(value, list):
        return len(value), all(isinstance(v, str) for v in value)
    # Plain {name} fields only, so that formatting can never fail while drawing.
    return {(name, spec, conversion)
            for _, name, spec, conversion in string.Formatter().parse(value) if name is not None}


def problems(texts, reference):
    """{key: reason} for the texts that cannot be used."""
    found = {}
    for key in reference.keys() | texts.keys():
        if key not in texts:
            found[key] = "missing"
        elif key not in reference:
            found[key] = "unknown"
        elif type(texts[key]) is not type(reference[key]):
            found[key] = "wrong type"
        else:
            try:
                if _shape(texts[key]) != _shape(reference[key]):
                    found[key] = "different placeholders or length"
            except ValueError as e:
                found[key] = str(e)
    return found


def load(code):
    """The texts of a language. A mistake in its file is logged, never fatal."""
    reference = read(DEFAULT)
    if code == DEFAULT:
        return reference
    try:
        texts = read(code)
    except (OSError, ValueError) as e:
        print(f"language {code}: {e}", flush=True)
        return reference
    wrong = problems(texts, reference)
    for key, reason in sorted(wrong.items()):
        print(f"language {code}: {key}: {reason}", flush=True)
    return reference | {k: v for k, v in texts.items() if k not in wrong}

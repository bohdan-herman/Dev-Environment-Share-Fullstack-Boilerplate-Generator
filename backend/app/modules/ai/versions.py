"""Výběr verze Node.js a Pythonu podle požadavku projektu (např. ">=18" nebo "^3.10")."""

import re

Version = tuple[int, ...]

# Podporované verze v pořadí, v jakém se mají zkoušet.
NODE_VERSIONS: tuple[Version, ...] = ((24,), (22,), (26,), (20,), (18,))
PYTHON_VERSIONS: tuple[Version, ...] = ((3, 12), (3, 13), (3, 11), (3, 14), (3, 10), (3, 9))

# Kódová jména LTS verzí Node.js v souboru .nvmrc (lts/jod).
_NODE_LTS_NAMES = {"hydrogen": "18", "iron": "20", "jod": "22", "krypton": "24"}

# Delší požadavek žádný skutečný projekt nemá, jen by zdržoval regulární výrazy.
MAX_SPEC_LENGTH = 200

_COMPARATOR = re.compile(r"(\^|~=|~|>=|<=|===?|!=|=|>|<)?\s*v?(\d+(?:\.(?:\d+|[xX*]))*)")
_RANGE = re.compile(r"v?(\d[\w.]*)\s+-\s+v?(\d[\w.]*)")


def _matches(version: Version, operator: str, target: Version) -> bool:
    """Porovnává jen části, které má i version (u Node.js hlavní verzi, u Pythonu dvě)."""
    size = min(len(version), len(target))
    left, right = version[:size], target[:size]
    has_rest = any(target[size:])
    match operator:
        case ">=":
            return left >= right
        case ">":
            return left > right or (left == right and len(target) > size)
        case "<=":
            return left <= right
        case "<":
            return left < right or (left == right and has_rest)
        case "^":
            return left[0] == right[0] and left >= right
        case "~=" if len(target) <= len(version):
            # ~=3.10 znamená >=3.10 a zároveň 3.x
            return left[0] == right[0] and left >= right
        case "!=":
            return left != right or len(target) > size
        case _:
            return left == right


def pick_version(spec: str | None, supported: tuple[Version, ...]) -> str | None:
    """První podporovaná verze, která požadavku vyhoví.

    Když nevyhoví žádná, vrátí verzi uvedenou v požadavku (např. starou "3.7"). None =
    požadavek nic neurčuje, nebo z něj konkrétní verze neplyne.
    """
    if not spec or len(spec) > MAX_SPEC_LENGTH:
        return None
    name = spec.strip().lower().removeprefix("lts/")
    spec = _RANGE.sub(r">=\1 <=\2", _NODE_LTS_NAMES.get(name, spec))
    alternatives: list[list[tuple[str, Version]]] = []
    for part in spec.split("||"):
        comparators = [
            (operator, tuple(int(number) for number in re.findall(r"\d+", numbers)))
            for operator, numbers in _COMPARATOR.findall(part)
        ]
        if comparators:
            alternatives.append(comparators)
    if not alternatives:
        return None
    for version in supported:
        if any(all(_matches(version, *item) for item in group) for group in alternatives):
            return ".".join(map(str, version))
    named = [
        target
        for group in alternatives
        for operator, target in group
        if operator not in ("<", ">", "!=")
    ]
    return ".".join(map(str, named[0][: len(supported[0])])) if named else None

"""Zadání pro Claude. Verze se ukládá u každé analýzy, aby šly výsledky porovnat."""

# Při každé změně zadání verzi zvýšit.
PROMPT_VERSION = "0"

SYSTEM_PROMPT = (
    "Jsi zkušený vývojář. Z dat o repozitáři napiš česky stručný popis projektu: co dělá a jaké "
    "technologie používá. Vycházej jen z dodaných dat a nic si nevymýšlej."
)

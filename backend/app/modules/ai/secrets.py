"""Maskování tajných hodnot v souborech repozitáře před odesláním do Claude API.

Hodnoty se hledají podle známého tvaru (tokeny GitHubu, AWS, Stripe…) a podle názvu
(PASSWORD, SECRET, API_KEY…). Je to pojistka, ne záruka: repozitář je veřejný a autor do něj
tajné hodnoty nemá dávat. Raději se skryje něco navíc – AI skutečné hodnoty nepotřebuje.
"""

import re

MASK = "[SKRYTO]"

# --- Hodnoty, které se poznají samy podle tvaru -------------------------------------------

_KNOWN_SECRETS = re.compile(
    r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY(?: BLOCK)?-----"
    # Konec klíče může chybět, když je soubor oříznutý.
    r"[\s\S]*?(?:-----END [A-Z ]{0,30}PRIVATE KEY(?: BLOCK)?-----|\Z)"
    r"|(?<![A-Za-z0-9])(?:"
    r"gh[opsur]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}"  # GitHub, GitLab
    r"|sk-[\w-]{20,}"  # Anthropic, OpenAI
    r"|(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}|whsec_[A-Za-z0-9+/=]{10,}"  # Stripe
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"  # AWS
    r"|AIza[\w-]{35}|GOCSPX-[\w-]{20,}"  # Google
    r"|xox[abeoprs]-[A-Za-z0-9-]{10,}"  # Slack
    r"|npm_[A-Za-z0-9]{30,}|pypi-[\w-]{30,}|hf_[A-Za-z0-9]{20,}"
    r"|SG\.[\w-]{16,}\.[\w-]{16,}"  # SendGrid
    r"|eyJ[\w-]{8,}\.eyJ[\w-]{8,}(?:\.[\w-]*)?"  # JWT
    r")"
)
_WEBHOOK = re.compile(
    r"(hooks\.slack\.com/services/|discord(?:app)?\.com/api/webhooks/)[\w/-]+", re.IGNORECASE
)
_AUTH_HEADER = re.compile(r"\b((?:bearer|basic)\s+)[\w.~+/=-]{16,}", re.IGNORECASE)

# --- Hodnoty podle názvu ------------------------------------------------------------------

_NAME = (
    # Tato slova stačí kdekoli v názvu: DB_PASSWORD, PGPASSWORD, clientSecret…
    r"(?:(?i:password|passwd|passphrase|secret)"
    # Kratší jen jako samostatná část názvu – jsonwebtoken je knihovna, ne token.
    r"|(?:(?<![A-Za-z])|(?<=[a-z])(?=[A-Z]))"
    r"(?i:token|pass|pwd|credentials?"
    r"|(?:api|access|private|auth|signing|encryption|master|app|stripe|service[_-]?role)[_-]?key))"
    r"(?:[_-]?(?i:key|base|id|value|hash|salt|prod|dev|test|\d{1,3})(?![A-Za-z]))*"
)
# Co se nemaskuje, protože to není tajná hodnota a AI z toho pozná, co projekt potřebuje.
_NOT_SECRET = (
    r"(?![\"']?(?:"
    # Odkaz na proměnnou: ${HESLO}, $HESLO, {{ heslo }}, process.env.HESLO…
    r"\$\{|\$\(|\$[A-Z_][A-Z0-9_]*\b|\{\{|<%|process\.env\b|import\.meta\b|os\.environ\b"
    r"|(?:os\.)?(?:getenv|env|config)\("
    # Verze knihovny a hodnoty ano/ne.
    r"|(?:[\^~]|[<>]=?)?\d+\.\d+[\w.-]*[\"']?(?:[\s,}\]]|$)|workspace:"
    r"|(?i:true|false|null|none)\b"
    r"))"
    # Prázdná hodnota, začátek objektu nebo seznamu, komentář.
    r"(?!(?:\"\"|'')(?:[\s,)}\]]|$)|[\[{][\"']?(?:\s|$)|\#\s)"
)
_VALUE = r"(\"(?:[^\"\\\n]|\\.)+\"|'(?:[^'\\\n]|\\.)+'|\S+)"

_ASSIGNMENT = re.compile(
    rf"({_NAME}[\"']?\]?\)?(?:"
    r"[ \t]*:[ \t]*[\w.\[\]| ]{1,40}=(?!=)[ \t]*"  # SECRET_KEY: str = "…"
    r"|[ \t]*(?:=>|:=|=(?!=)|:(?![:=?-]))[ \t]*"  # HESLO=…, heslo: …, "heslo": "…"
    r"|[ \t]*(?:\|\||\?\?|\bor\b)[ \t]*(?=[\"'])"  # process.env.SECRET || "…"
    r"|[ \t]*,[ \t]*(?:default[ \t]*=[ \t]*)?(?=[\"'])"  # getenv("SECRET", "…")
    rf")){_NOT_SECRET}{_VALUE}",
    re.MULTILINE,
)
# Dockerfile: ENV HESLO hodnota, příkazová řádka: --password hodnota
_SPACE_SEPARATED = re.compile(
    rf"(^[ \t]*(?:ENV|ARG)[ \t]+\w{{0,60}}?{_NAME}[ \t]+|--[a-z-]{{0,40}}?{_NAME}[ \t]+)"
    rf"(?!-){_NOT_SECRET}{_VALUE}",
    re.MULTILINE,
)
# ${HESLO:-výchozí}
_SHELL_DEFAULT = re.compile(rf"({_NAME}:?-)(?!\$)([^}}\s]+)(?=\}})")
# postgresql://uzivatel:heslo@server
_URL_PASSWORD = re.compile(r"(://[^\s:/@\"']{0,200}:)(?!\$)[^\s\"'<>]{1,300}@")


def _mask_value(match: re.Match[str]) -> str:
    """Nahradí hodnotu a zachová uvozovky i závorky, aby soubor zůstal čitelný."""
    prefix, value = match.groups()
    if MASK in value and value.strip("\"',;)}") == MASK:
        return match.group(0)
    if len(value) > 1 and value[0] in "\"'" and value[-1] == value[0]:
        return f"{prefix}{value[0]}{MASK}{value[0]}"
    ending = value[len(value.rstrip(",;)]}")) :]
    return f"{prefix}{MASK}{ending}"


def contains_known_secret(text: str) -> bool:
    """Hodnota, která se pozná sama podle tvaru: token, soukromý klíč, adresa webhooku."""
    return any(pattern.search(text) for pattern in (_KNOWN_SECRETS, _WEBHOOK, _AUTH_HEADER))


def is_real_secret(name: str, value: str) -> bool:
    """Tajná proměnná s hodnotou, která nevypadá jako zástupný text, ale jako vygenerovaná."""
    if contains_known_secret(value):
        return True
    url_password = re.search(r"://[^\s:/@]{0,200}:([^\s@]{1,300})@", value)
    if url_password:
        value = url_password.group(1)
    elif not re.search(rf"{_NAME}\Z", name):
        return False
    return len(value) >= 16 and bool(re.search(r"\d", value) and re.search(r"[A-Za-z]", value))


def mask_secrets(text: str) -> tuple[str, int]:
    """Vrátí text se skrytými hodnotami a jejich počet."""
    before = text.count(MASK)
    text = _KNOWN_SECRETS.sub(MASK, text)
    text = _WEBHOOK.sub(rf"\1{MASK}", text)
    text = _AUTH_HEADER.sub(rf"\1{MASK}", text)
    text = _URL_PASSWORD.sub(rf"\1{MASK}@", text)
    text = _SHELL_DEFAULT.sub(rf"\1{MASK}", text)
    text = _ASSIGNMENT.sub(_mask_value, text)
    text = _SPACE_SEPARATED.sub(_mask_value, text)
    return text, text.count(MASK) - before

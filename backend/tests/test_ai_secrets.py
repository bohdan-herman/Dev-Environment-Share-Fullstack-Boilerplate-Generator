"""Testy maskování tajných hodnot před odesláním do Claude API."""

import json
import time

import pytest

from app.modules.ai.secrets import MASK, mask_secrets

SECRET = "Tajne.Heslo-42"

# Ukázkové tokeny se skládají z částí, aby je GitHub nepovažoval za skutečný únik.
KNOWN_TOKENS = {
    "github": "ghp_" + "a1B2" * 9,
    "github-novy": "github_pat_" + "a1B2_" * 9,
    "gitlab": "glpat-" + "a1B2c" * 4,
    "anthropic": "sk-" + "ant-api03-" + "a1B2" * 8,
    "stripe": "sk_" + "live_" + "a1B2" * 6,
    "stripe-webhook": "whsec_" + "a1B2" * 8,
    "aws": "AKIA" + "ABCD" * 4,
    "google": "AIza" + "a1B2c" * 7,
    "slack": "xoxb-" + "123456-abcdef",
    "npm": "npm_" + "a1B2" * 9,
    "jwt": "eyJ" + "hbGciOiJI." + "eyJ" + "zdWIiOiIx." + "podpis_123",
}


@pytest.mark.parametrize("token", KNOWN_TOKENS.values(), ids=KNOWN_TOKENS.keys())
def test_known_token_is_masked_anywhere(token: str) -> None:
    text, count = mask_secrets(f"Spusť `curl {token}` a hotovo.")

    assert text == f"Spusť `curl {MASK}` a hotovo."
    assert count == 1


@pytest.mark.parametrize("ending", ["\n-----END RSA PRIVATE KEY-----\nkonec", ""])
def test_private_key_is_masked_even_without_end(ending: str) -> None:
    text, count = mask_secrets(f"klic:\n-----BEGIN RSA PRIVATE KEY-----\nMIIE\nabcd{ending}")

    assert "MIIE" not in text and "abcd" not in text
    assert text.endswith("konec" if ending else MASK)
    assert count == 1


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        # .env
        (f"DB_PASSWORD={SECRET}", f"DB_PASSWORD={MASK}"),
        (f'JWT_SECRET_KEY="{SECRET}"', f'JWT_SECRET_KEY="{MASK}"'),
        (f"export API_KEY='{SECRET}'", f"export API_KEY='{MASK}'"),
        (f"PGPASSWORD={SECRET}", f"PGPASSWORD={MASK}"),
        (f"SECRET_KEY_BASE={SECRET}", f"SECRET_KEY_BASE={MASK}"),
        (f"ADMIN_PASSWORD_2={SECRET}", f"ADMIN_PASSWORD_2={MASK}"),
        ("TOKEN=ab,cd#ef}gh", f"TOKEN={MASK}"),
        (f'SECRET="{SECRET}', f"SECRET={MASK}"),
        (f"DB_PASS={SECRET}", f"DB_PASS={MASK}"),
        (f"RAILS_MASTER_KEY={SECRET}", f"RAILS_MASTER_KEY={MASK}"),
        (f"APP_KEY=base64:{SECRET}", f"APP_KEY={MASK}"),
        (f"STRIPE_KEY={SECRET}", f"STRIPE_KEY={MASK}"),
        (f"SUPABASE_SERVICE_ROLE_KEY={SECRET}", f"SUPABASE_SERVICE_ROLE_KEY={MASK}"),
        # YAML a docker-compose
        (f"  POSTGRES_PASSWORD: {SECRET}", f"  POSTGRES_PASSWORD: {MASK}"),
        (f"  - MYSQL_ROOT_PASSWORD={SECRET}", f"  - MYSQL_ROOT_PASSWORD={MASK}"),
        (f"PASSWORD: ${{DB_PASSWORD:-{SECRET}}}", f"PASSWORD: ${{DB_PASSWORD:-{MASK}}}"),
        # JSON
        (f'{{"clientSecret": "{SECRET}", "a": 1}}', f'{{"clientSecret": "{MASK}", "a": 1}}'),
        (f'"accessToken":"{SECRET}"', f'"accessToken":"{MASK}"'),
        # Python a JavaScript
        (f'SECRET_KEY = "{SECRET}"', f'SECRET_KEY = "{MASK}"'),
        (f'SECRET_KEY: str = "{SECRET}"', f'SECRET_KEY: str = "{MASK}"'),
        (f'os.getenv("SECRET_KEY", "{SECRET}")', f'os.getenv("SECRET_KEY", "{MASK}")'),
        (
            f'config("SECRET_KEY", default="{SECRET}")',
            f'config("SECRET_KEY", default="{MASK}")',
        ),
        (f"process.env.JWT_SECRET || '{SECRET}'", f"process.env.JWT_SECRET || '{MASK}'"),
        (f"apiKey: '{SECRET}',", f"apiKey: '{MASK}',"),
        (f"auth: {{ user: 'jan', pass: '{SECRET}' }}", f"auth: {{ user: 'jan', pass: '{MASK}' }}"),
        # Dockerfile a příkazová řádka
        (f"ENV DB_PASSWORD {SECRET}", f"ENV DB_PASSWORD {MASK}"),
        (f"ENV DB_PASSWORD={SECRET}", f"ENV DB_PASSWORD={MASK}"),
        (f"redis-server --requirepassword {SECRET}", f"redis-server --requirepassword {MASK}"),
        # Adresy a hlavičky
        (f"postgresql://jan:{SECRET}@db:5432/app", f"postgresql://jan:{MASK}@db:5432/app"),
        (f"redis://:{SECRET}@redis", f"redis://:{MASK}@redis"),
        ("mysql://jan:he@slo@db/app", f"mysql://jan:{MASK}@db/app"),
        (
            "Authorization: Bearer abcdefghijklmnop1234",
            f"Authorization: Bearer {MASK}",
        ),
        (
            "https://hooks.slack.com/services/" + "T000/B000/abcdef",
            f"https://hooks.slack.com/services/{MASK}",
        ),
    ],
)
def test_value_is_masked_and_rest_is_kept(source: str, expected: str) -> None:
    assert mask_secrets(source) == (expected, 1)


@pytest.mark.parametrize(
    "source",
    [
        # Prázdné hodnoty a odkazy na proměnné
        "DB_PASSWORD=",
        'DB_PASSWORD=""',
        "DB_PASSWORD=\nPORT=8000",
        "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}",
        "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?chybí heslo}",
        'PASSWORD="$DB_PASSWORD"',
        "const secret = process.env.JWT_SECRET",
        'SECRET_KEY = os.environ["SECRET_KEY"]',
        "token: {{ secrets.TOKEN }}",
        "postgresql://${DB_USER}:${DB_PASSWORD}@db/app",
        # Knihovny a jejich verze
        '"jsonwebtoken": "^9.0.2"',
        "bypass: 1\ncompass=sever",
        '"@scope/generate-password": "^2.1.0"',
        '"csrf-token": "1.0.0",',
        "huggingface-token==1.2",
        "detect-secrets>=1.4",
        # Nastavení, které tajné není
        "ACCESS_TOKEN_EXPIRE_MINUTES=30",
        "PASSWORD_MIN_LENGTH=8",
        "persist-credentials: false",
        "secrets:\n  db_password:\n    file: heslo.txt",
        '"token": {\n  "typ": "jwt"\n}',
        # Běžný text a adresy
        "Pro přihlášení použijte svůj token z nastavení.",
        "Aplikace běží na http://localhost:8000/docs a http://127.0.0.1:5173",
        "https://github.com/fastapi/fastapi",
        "task-manager-with-a-very-long-name",
        "git clone git@github.com:fastapi/fastapi.git",
    ],
)
def test_harmless_text_is_not_changed(source: str) -> None:
    assert mask_secrets(source) == (source, 0)


def test_masking_twice_changes_nothing() -> None:
    source = f'A_PASSWORD={SECRET}\n{{"token": "{SECRET}"}}\nENV API_KEY {SECRET}\n'

    once, count = mask_secrets(source)

    assert count == 3
    assert mask_secrets(once) == (once, 0)


def test_json_stays_valid() -> None:
    source = json.dumps(
        {"name": "app", "config": {"dbPassword": SECRET, "port": 1}, "tokens": [1, 2]}, indent=2
    )

    text, _ = mask_secrets(source)

    assert json.loads(text)["config"] == {"dbPassword": MASK, "port": 1}


@pytest.mark.parametrize(
    "source",
    [
        "a" * 50_000,
        "://a:" * 10_000,
        "password" * 6_000,
        "-----BEGIN PRIVATE KEY-----" * 1_800,
        "SECRET_KEY: " + "str " * 12_000,
        '"' * 50_000,
        "--a-" * 12_000,
        "secret_key_" * 4_500,
    ],
    ids=range(8),
)
def test_malicious_text_does_not_slow_down_server(source: str) -> None:
    start = time.perf_counter()
    mask_secrets(source)

    assert time.perf_counter() - start < 1

"""Testy parsování a normalizace odkazu na repozitář."""

import pytest

from app.modules.projects.url_parser import InvalidRepoUrlError, RepoRef, parse_repo_url

# --- Platné odkazy -----------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "owner", "name"),
    [
        # Základní tvary
        ("https://github.com/fastapi/fastapi", "fastapi", "fastapi"),
        ("http://github.com/fastapi/fastapi", "fastapi", "fastapi"),
        ("https://www.github.com/fastapi/fastapi", "fastapi", "fastapi"),
        ("github.com/fastapi/fastapi", "fastapi", "fastapi"),
        ("HTTPS://GitHub.com/fastapi/fastapi", "fastapi", "fastapi"),
        # Koncovky a lomítka
        ("https://github.com/fastapi/fastapi/", "fastapi", "fastapi"),
        ("https://github.com/fastapi/fastapi.git", "fastapi", "fastapi"),
        ("https://github.com/fastapi/fastapi.GIT", "fastapi", "fastapi"),
        ("https://github.com//fastapi//fastapi", "fastapi", "fastapi"),
        ("  https://github.com/fastapi/fastapi  ", "fastapi", "fastapi"),
        # Odkazy na části repozitáře
        ("https://github.com/fastapi/fastapi/tree/master/docs", "fastapi", "fastapi"),
        ("https://github.com/fastapi/fastapi/blob/master/README.md", "fastapi", "fastapi"),
        ("https://github.com/fastapi/fastapi/issues/123", "fastapi", "fastapi"),
        ("https://github.com/fastapi/fastapi?tab=readme-ov-file", "fastapi", "fastapi"),
        ("https://github.com/fastapi/fastapi#instalace", "fastapi", "fastapi"),
        # SSH odkaz z tlačítka Code
        ("git@github.com:fastapi/fastapi.git", "fastapi", "fastapi"),
        # Různá jména
        ("https://github.com/vitejs/vite-plugin-react", "vitejs", "vite-plugin-react"),
        ("https://github.com/Microsoft/TypeScript", "Microsoft", "TypeScript"),
        ("https://github.com/user-123/my_repo.v2", "user-123", "my_repo.v2"),
        ("https://github.com/a/b", "a", "b"),
        ("https://github.com/owner/.github", "owner", ".github"),
    ],
)
def test_valid_urls_are_parsed(url: str, owner: str, name: str) -> None:
    ref = parse_repo_url(url)

    assert ref == RepoRef(owner=owner, name=name)
    assert ref.url == f"https://github.com/{owner}/{name}"


def test_canonical_url_is_same_for_all_variants() -> None:
    variants = [
        "https://github.com/fastapi/fastapi",
        "github.com/fastapi/fastapi/",
        "https://www.github.com/fastapi/fastapi.git",
        "git@github.com:fastapi/fastapi.git",
        "https://github.com/fastapi/fastapi/tree/master",
    ]

    assert {parse_repo_url(url).url for url in variants} == {"https://github.com/fastapi/fastapi"}


def test_key_ignores_case() -> None:
    assert parse_repo_url("https://github.com/Microsoft/TypeScript").key == "microsoft/typescript"
    assert parse_repo_url("https://github.com/microsoft/typescript").key == "microsoft/typescript"


def test_full_name() -> None:
    assert parse_repo_url("https://github.com/fastapi/fastapi").full_name == "fastapi/fastapi"


# --- Neplatné odkazy ---------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "message"),
    [
        # Prázdné a nesmyslné vstupy
        ("", "Zadejte odkaz"),
        ("   ", "Zadejte odkaz"),
        ("https://github.com/fastapi/fast api", "mezery"),
        ("https://github.com/" + "a" * 500, "příliš dlouhý"),
        # Jiné služby a domény
        ("https://gitlab.com/fastapi/fastapi", "github.com"),
        ("https://bitbucket.org/fastapi/fastapi", "github.com"),
        ("https://gist.github.com/user/abc123", "github.com"),
        ("https://fastapi.github.io/fastapi", "github.com"),
        ("https://github.com.evil.cz/fastapi/fastapi", "github.com"),
        ("https://evil.cz/github.com/fastapi/fastapi", "github.com"),
        ("https://github.com:8080/fastapi/fastapi", "github.com"),
        ("https://github.com:abc/fastapi/fastapi", "port"),
        # Jiná schémata a přihlašovací údaje
        ("ftp://github.com/fastapi/fastapi", "https://"),
        ("javascript:alert(1)", "https://"),
        ("mailto:jan@example.cz", "https://"),
        ("file:///etc/passwd", "https://"),
        ("https://user:heslo@github.com/fastapi/fastapi", "přihlašovací údaje"),
        # Neúplné odkazy
        ("https://github.com", "vést na repozitář"),
        ("https://github.com/", "vést na repozitář"),
        ("https://github.com/fastapi", "vést na repozitář"),
        ("git@github.com:fastapi", "vést na repozitář"),
        # Neplatná jména
        ("https://github.com/-fastapi/fastapi", "vlastník"),
        ("https://github.com/fastapi-/fastapi", "vlastník"),
        ("https://github.com/fast--api/fastapi", "vlastník"),
        ("https://github.com/" + "a" * 40 + "/repo", "vlastník"),
        ("https://github.com/fast_api/fastapi", "vlastník"),
        ("https://github.com/settings/profile", "vlastník"),
        ("https://github.com/orgs/fastapi", "vlastník"),
        ("https://github.com/fastapi/fast%20api", "název"),
        ("https://github.com/fastapi/..", "název"),
        ("https://github.com/fastapi/.git", "název"),
        ("https://github.com/fastapi/" + "a" * 101, "název"),
    ],
)
def test_invalid_urls_are_rejected(url: str, message: str) -> None:
    with pytest.raises(InvalidRepoUrlError, match=message):
        parse_repo_url(url)


def test_error_is_value_error() -> None:
    """Chybu lze použít v Pydantic validátoru (ten zachytává ValueError)."""
    assert issubclass(InvalidRepoUrlError, ValueError)

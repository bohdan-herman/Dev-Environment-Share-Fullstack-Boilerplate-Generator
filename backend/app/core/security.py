"""Bezpečnost hesel – hashování (bcrypt) a pravidla pro sílu hesla."""

import bcrypt

from app.core.config import get_settings

PASSWORD_MIN_LENGTH = 8
# bcrypt zpracuje nejvýše 72 bajtů – delší heslo by se oříznulo, proto ho nepovolujeme.
PASSWORD_MAX_BYTES = 72


def hash_password(password: str) -> str:
    """Vrátí bcrypt hash hesla. Každé volání použije novou náhodnou sůl."""
    salt = bcrypt.gensalt(rounds=get_settings().bcrypt_rounds)
    return bcrypt.hashpw(password.encode(), salt).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Ověří heslo proti uloženému hashi. Při neplatném hashi nebo heslu vrátí False."""
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def password_problems(password: str) -> list[str]:
    """Vrátí seznam porušených pravidel pro heslo (prázdný seznam = heslo je v pořádku)."""
    problems: list[str] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"Heslo musí mít alespoň {PASSWORD_MIN_LENGTH} znaků.")
    if len(password.encode()) > PASSWORD_MAX_BYTES:
        problems.append("Heslo je příliš dlouhé.")
    if not any(char.isalpha() for char in password):
        problems.append("Heslo musí obsahovat alespoň jedno písmeno.")
    if not any(char.isdigit() for char in password):
        problems.append("Heslo musí obsahovat alespoň jednu číslici.")
    if password != password.strip():
        problems.append("Heslo nesmí začínat ani končit mezerou.")
    return problems


def validate_password_strength(password: str) -> str:
    """Vrátí heslo, pokud splňuje pravidla, jinak vyhodí ValueError se všemi důvody.

    Hodí se jako validátor v Pydantic schématech (registrace, změna hesla).
    """
    problems = password_problems(password)
    if problems:
        raise ValueError(" ".join(problems))
    return password

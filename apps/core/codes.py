import secrets

# No 0/O/1/I to avoid confusion when read aloud or typed by staff.
SHORT_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def random_short_code(length: int = 10) -> str:
    return "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(length))


def random_token(nbytes: int = 24) -> str:
    return secrets.token_urlsafe(nbytes)

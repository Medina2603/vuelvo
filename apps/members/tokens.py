from django.core import signing

SALT = "selloclub.card"


def card_token(member) -> str:
    return signing.Signer(salt=SALT).sign(str(member.serial_number)).split(":", 1)[1]


def check_card_token(member, token: str) -> bool:
    try:
        value = signing.Signer(salt=SALT).unsign(f"{member.serial_number}:{token}")
    except signing.BadSignature:
        return False
    return value == str(member.serial_number)

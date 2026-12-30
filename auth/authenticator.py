import getpass
import hashlib
import hmac
from collections.abc import Callable


PASSWORD_SALT = b"tripgenie-v1-salt"
PASSWORD_ITERATIONS = 200_000
PASSWORD_HASH = "475b8ae81abe9f5cb72620948d76f2521d843c2ce9b8fae204e0f4f43d7854d8"
MAX_TRIES = 3
LOCK_MINUTES = 5


def check_password(candidate: str) -> bool:
    candidate_hash = hashlib.pbkdf2_hmac(
        "sha256",
        candidate.encode("utf-8"),
        PASSWORD_SALT,
        PASSWORD_ITERATIONS,
    ).hex()

    return hmac.compare_digest(candidate_hash, PASSWORD_HASH)


def login(
    record_attempt: Callable[[bool], None],
    failures_in_last_minutes: Callable[[int], int],
    read_password: Callable[[str], str] = getpass.getpass,
) -> bool:
    if failures_in_last_minutes(LOCK_MINUTES) >= MAX_TRIES:
        print(
            f"Too many wrong passwords. Please wait "
            f"{LOCK_MINUTES} minutes and try again."
        )
        return False

    for attempt in range(1, MAX_TRIES + 1):
        candidate = read_password("TripGenie password: ")
        success = check_password(candidate)
        record_attempt(success)

        if success:
            return True

        print(f"Wrong password ({attempt}/{MAX_TRIES}).")

    return False

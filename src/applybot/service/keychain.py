"""The Anthropic API key in the operating system's keychain.

On Windows that's Credential Manager, on macOS the Keychain, on Linux the Secret Service.
The `keyring` library talks to whichever one the computer has. Storing the key there
instead of a text file means it's encrypted with the user's login and never sits in the
project folder, where it could end up in a commit or a backup.

Some computers have no keychain (a Linux server, a Docker container). There, `keyring`
raises `keyring.errors.NoKeyringError` (a subclass of `keyring.errors.KeyringError`).
"""

import keyring
from keyring.errors import KeyringError

SERVICE = "ApplyBot"  # how the entry is labelled in the keychain
ACCOUNT = "anthropic_api_key"  # the "username" part of the entry


class KeychainError(RuntimeError):
    """The key couldn't be stored, e.g. because this computer has no keychain."""


def save_api_key(key: str) -> None:
    """Store `key` in the keychain, replacing any key stored before.

    Raises KeychainError if it can't be stored (no keychain available), with a message
    the user can act on.
    """
    try:
        keyring.set_password(SERVICE, ACCOUNT, key)
    except KeyringError as error:
        raise KeychainError("Key cannot be stored, this computer has no keychain.") from error


def load_api_key() -> str | None:
    """The stored key, or None if no key is stored.

    Also None when this computer has no keychain: ApplyBot then falls back to the
    ANTHROPIC_API_KEY environment variable, so this must not raise.
    """
    try:
        return keyring.get_password(SERVICE, ACCOUNT)
    except KeyringError:
        return None


def delete_api_key() -> bool:
    """Remove the stored key. True if a key was removed, False if none was stored.

    Deleting when nothing is stored (or when there's no keychain) is not an error.
    """
    if load_api_key():
        keyring.delete_password(SERVICE, ACCOUNT)
        return True
    return False

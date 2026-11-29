"""The keychain functions, against a fake keychain (so no test touches your real one)."""

from collections.abc import Iterator

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.backends import fail
from keyring.errors import PasswordDeleteError

from applybot.service.keychain import (
    ACCOUNT,
    SERVICE,
    KeychainError,
    delete_api_key,
    load_api_key,
    save_api_key,
)


class MemoryKeyring(KeyringBackend):
    """A keychain that lives in a dict, behaving like a real one."""

    priority = 1

    def __init__(self) -> None:
        super().__init__()  # type: ignore[no-untyped-call]
        self.entries: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.entries.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.entries[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self.entries:
            raise PasswordDeleteError("No such password.")
        del self.entries[(service, username)]


@pytest.fixture
def memory() -> Iterator[MemoryKeyring]:
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture
def no_keychain() -> Iterator[None]:
    """Like a Linux server or Docker container: keyring has no backend to use."""
    previous = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())  # type: ignore[no-untyped-call]
    yield
    keyring.set_keyring(previous)


def test_save_then_load(memory: MemoryKeyring) -> None:
    save_api_key("sk-test-1")
    assert load_api_key() == "sk-test-1"
    assert memory.entries == {(SERVICE, ACCOUNT): "sk-test-1"}  # stored under ApplyBot's name


def test_save_replaces_the_old_key(memory: MemoryKeyring) -> None:
    save_api_key("sk-old")
    save_api_key("sk-new")
    assert load_api_key() == "sk-new"


def test_nothing_stored(memory: MemoryKeyring) -> None:
    assert load_api_key() is None


def test_delete(memory: MemoryKeyring) -> None:
    save_api_key("sk-test-1")
    assert delete_api_key() is True
    assert load_api_key() is None


def test_delete_when_nothing_is_stored(memory: MemoryKeyring) -> None:
    assert delete_api_key() is False


def test_no_keychain_load_and_delete_quietly(no_keychain: None) -> None:
    assert load_api_key() is None
    assert delete_api_key() is False


def test_no_keychain_save_fails_clearly(no_keychain: None) -> None:
    with pytest.raises(KeychainError) as error:
        save_api_key("sk-test-1")
    assert str(error.value)  # a message the user can act on, not an empty error
    assert "sk-test-1" not in str(error.value)  # never echo the key

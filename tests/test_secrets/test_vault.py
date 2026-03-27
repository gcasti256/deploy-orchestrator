"""Tests for deploy_orchestrator.secrets.crypto and deploy_orchestrator.secrets.vault."""

from __future__ import annotations

import pytest
from cryptography.fernet import InvalidToken

from deploy_orchestrator.secrets.crypto import decrypt_value, derive_key, encrypt_value
from deploy_orchestrator.secrets.vault import SecretVault

# ---------------------------------------------------------------------------
# crypto.derive_key
# ---------------------------------------------------------------------------


def test_derive_key_deterministic():
    """derive_key with the same password and salt produces the same key."""
    key1, salt = derive_key("my-password")
    key2, _ = derive_key("my-password", salt=salt)
    assert key1 == key2


def test_derive_key_different_salt():
    """derive_key with different salts produces different keys."""
    key1, salt1 = derive_key("my-password")
    key2, salt2 = derive_key("my-password")
    # Two calls without an explicit salt generate random salts.
    # It is technically possible (but astronomically unlikely) that both
    # random salts are identical, so we assert both differ.
    assert salt1 != salt2
    assert key1 != key2


# ---------------------------------------------------------------------------
# crypto.encrypt_value / decrypt_value
# ---------------------------------------------------------------------------


def test_encrypt_decrypt_roundtrip():
    """Encrypting then decrypting a value returns the original plaintext."""
    key, _ = derive_key("secret-password")
    plaintext = "super-secret-database-url"
    token = encrypt_value(plaintext, key)
    assert decrypt_value(token, key) == plaintext


def test_decrypt_wrong_key():
    """Decrypting with the wrong key raises InvalidToken."""
    key1, _ = derive_key("password-one")
    key2, _ = derive_key("password-two")
    token = encrypt_value("some-value", key1)
    with pytest.raises(InvalidToken):
        decrypt_value(token, key2)


# ---------------------------------------------------------------------------
# SecretVault — basic CRUD
# ---------------------------------------------------------------------------


def test_vault_set_get(tmp_path):
    """Setting a secret and getting it back returns the original value."""
    vault = SecretVault(tmp_path / "vault", "master-pw")
    vault.set("DB_URL", "postgres://localhost/mydb")
    assert vault.get("DB_URL") == "postgres://localhost/mydb"


def test_vault_overwrite(tmp_path):
    """Setting the same key twice overwrites the previous value."""
    vault = SecretVault(tmp_path / "vault", "master-pw")
    vault.set("TOKEN", "old-value")
    vault.set("TOKEN", "new-value")
    assert vault.get("TOKEN") == "new-value"


def test_vault_delete(tmp_path):
    """Deleting a secret means get raises KeyError."""
    vault = SecretVault(tmp_path / "vault", "master-pw")
    vault.set("TEMP", "temporary")
    vault.delete("TEMP")
    with pytest.raises(KeyError):
        vault.get("TEMP")


def test_vault_delete_missing_raises(tmp_path):
    """Deleting a non-existent secret raises KeyError."""
    vault = SecretVault(tmp_path / "vault", "master-pw")
    with pytest.raises(KeyError):
        vault.delete("DOES_NOT_EXIST")


def test_vault_list_keys(tmp_path):
    """list_keys returns a sorted list of all stored secret keys."""
    vault = SecretVault(tmp_path / "vault", "master-pw")
    vault.set("CHARLIE", "c")
    vault.set("ALPHA", "a")
    vault.set("BRAVO", "b")
    assert vault.list_keys() == ["ALPHA", "BRAVO", "CHARLIE"]


# ---------------------------------------------------------------------------
# SecretVault — environments
# ---------------------------------------------------------------------------


def test_vault_environments(tmp_path):
    """list_environments returns sorted names of environments that have secrets."""
    vault = SecretVault(tmp_path / "vault", "master-pw")
    vault.set("KEY", "val-dev", environment="dev")
    vault.set("KEY", "val-prod", environment="prod")
    assert vault.list_environments() == ["dev", "prod"]


def test_vault_environment_isolation(tmp_path):
    """A secret set in one environment is not visible in another."""
    vault = SecretVault(tmp_path / "vault", "master-pw")
    vault.set("ISOLATED", "only-in-dev", environment="dev")
    with pytest.raises(KeyError):
        vault.get("ISOLATED", environment="prod")


# ---------------------------------------------------------------------------
# SecretVault — persistence across instances
# ---------------------------------------------------------------------------


def test_vault_persistence(tmp_path):
    """A new SecretVault with the same dir and password reads stored secrets."""
    vault_dir = tmp_path / "vault"
    vault1 = SecretVault(vault_dir, "master-pw")
    vault1.set("PERSIST_KEY", "persist-value", environment="staging")

    # Create a completely new instance pointing at the same directory.
    vault2 = SecretVault(vault_dir, "master-pw")
    assert vault2.get("PERSIST_KEY", environment="staging") == "persist-value"

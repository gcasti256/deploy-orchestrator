"""Secrets vault — encrypted per-environment secret storage backed by the filesystem."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from deploy_orchestrator.secrets.crypto import decrypt_value, derive_key, encrypt_value

logger = logging.getLogger(__name__)


class SecretVault:
    """Manage secrets as encrypted JSON files, one per environment.

    Each environment's secrets are stored in a single file at
    ``<vault_dir>/<environment>.vault``.  The file contains a JSON object
    mapping secret keys to Fernet-encrypted values.  A salt file
    (``<vault_dir>/.salt``) is created once and reused for key derivation.

    Example::

        vault = SecretVault(Path("/etc/deploy/secrets"), "my-master-password")
        vault.set("DATABASE_URL", "postgres://...", environment="production")
        url = vault.get("DATABASE_URL", environment="production")
    """

    def __init__(self, vault_dir: Path, master_password: str) -> None:
        self.vault_dir = vault_dir
        self.vault_dir.mkdir(parents=True, exist_ok=True)

        # Derive the encryption key from the master password.
        # Persist the salt so the same key is derived across restarts.
        salt_path = self.vault_dir / ".salt"
        if salt_path.exists():
            salt = salt_path.read_bytes()
            self._key, _ = derive_key(master_password, salt=salt)
        else:
            self._key, salt = derive_key(master_password)
            salt_path.write_bytes(salt)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set(self, key: str, value: str, environment: str = "default") -> None:
        """Encrypt and store a secret.

        Args:
            key: The secret name (e.g. ``DATABASE_URL``).
            value: The plaintext secret value.
            environment: The environment scope for this secret.
        """
        secrets = self._load(environment)
        secrets[key] = encrypt_value(value, self._key)
        self._save(environment, secrets)
        logger.info("Secret %r set in environment %r", key, environment)

    def get(self, key: str, environment: str = "default") -> str:
        """Retrieve and decrypt a secret.

        Args:
            key: The secret name.
            environment: The environment scope.

        Returns:
            The decrypted plaintext value.

        Raises:
            KeyError: If the secret does not exist in the given environment.
        """
        secrets = self._load(environment)
        if key not in secrets:
            raise KeyError(f"Secret {key!r} not found in environment {environment!r}")
        return decrypt_value(secrets[key], self._key)

    def delete(self, key: str, environment: str = "default") -> None:
        """Remove a secret.

        Args:
            key: The secret name to remove.
            environment: The environment scope.

        Raises:
            KeyError: If the secret does not exist.
        """
        secrets = self._load(environment)
        if key not in secrets:
            raise KeyError(f"Secret {key!r} not found in environment {environment!r}")
        del secrets[key]
        self._save(environment, secrets)
        logger.info("Secret %r deleted from environment %r", key, environment)

    def list_keys(self, environment: str = "default") -> list[str]:
        """List all secret keys for an environment.

        Args:
            environment: The environment scope.

        Returns:
            Sorted list of secret key names.
        """
        secrets = self._load(environment)
        return sorted(secrets.keys())

    def list_environments(self) -> list[str]:
        """List environments that have stored secrets.

        Returns:
            Sorted list of environment names.
        """
        envs: list[str] = []
        for path in self.vault_dir.glob("*.vault"):
            envs.append(path.stem)
        return sorted(envs)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _vault_path(self, environment: str) -> Path:
        """Return the filesystem path for an environment's vault file."""
        return self.vault_dir / f"{environment}.vault"

    def _load(self, environment: str) -> dict[str, str]:
        """Load the encrypted secrets dict for *environment*."""
        path = self._vault_path(environment)
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                logger.warning("Vault file %s has unexpected format; resetting", path)
                return {}
            return data
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Failed to read vault file %s: %s", path, exc)
            return {}

    def _save(self, environment: str, secrets: dict[str, str]) -> None:
        """Persist the encrypted secrets dict for *environment*."""
        path = self._vault_path(environment)
        path.write_text(json.dumps(secrets, indent=2), encoding="utf-8")

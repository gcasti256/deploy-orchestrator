"""Tests for compose/validator.py — ComposeValidator."""

from __future__ import annotations

from pathlib import Path

import yaml

from deploy_orchestrator.compose.validator import ComposeValidator


def _validator() -> ComposeValidator:
    return ComposeValidator()


# ------------------------------------------------------------------
# Tests
# ------------------------------------------------------------------


class TestComposeValidator:
    def test_valid_compose(self):
        """A well-formed compose dict validates with no errors."""
        compose = {
            "services": {
                "web": {"image": "nginx", "ports": ["80:80"]},
            },
        }
        errors = _validator().validate(compose)
        assert errors == []

    def test_missing_services(self):
        """An empty dict (no services, no version) produces errors."""
        errors = _validator().validate({})
        assert len(errors) > 0
        assert any("services" in e.lower() for e in errors)

    def test_missing_image(self):
        """A service without image or build is flagged."""
        compose = {
            "services": {
                "web": {"ports": ["80:80"]},
            },
        }
        errors = _validator().validate(compose)
        assert any("image" in e or "build" in e for e in errors)

    def test_invalid_port(self):
        """A non-numeric port string like 'abc' is flagged as invalid."""
        compose = {
            "services": {
                "web": {"image": "nginx", "ports": ["abc"]},
            },
        }
        errors = _validator().validate(compose)
        assert any("port" in e.lower() for e in errors)

    def test_invalid_volume(self):
        """A volume string without a colon separator is flagged."""
        compose = {
            "services": {
                "web": {"image": "nginx", "volumes": ["nocolon"]},
            },
        }
        errors = _validator().validate(compose)
        assert any("volume" in e.lower() for e in errors)

    def test_depends_on_missing(self):
        """depends_on referencing a nonexistent service is flagged."""
        compose = {
            "services": {
                "web": {"image": "nginx", "depends_on": ["db"]},
            },
        }
        errors = _validator().validate(compose)
        assert any("db" in e for e in errors)

    def test_circular_dependency(self):
        """A circular dependency (A -> B -> A) is detected."""
        compose = {
            "services": {
                "a": {"image": "img", "depends_on": ["b"]},
                "b": {"image": "img", "depends_on": ["a"]},
            },
        }
        errors = _validator().validate(compose)
        assert any("circular" in e.lower() for e in errors)

    def test_validate_file(self, tmp_path: Path):
        """validate_file reads a YAML file from disk and returns no errors for valid input."""
        compose = {
            "services": {
                "web": {"image": "nginx", "ports": ["80:80"]},
            },
        }
        file_path = tmp_path / "docker-compose.yml"
        file_path.write_text(yaml.dump(compose), encoding="utf-8")

        errors = ComposeValidator.validate_file(file_path)
        assert errors == []

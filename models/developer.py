"""Developer information shown in the app and printed in every PDF footer."""
from __future__ import annotations

from dataclasses import dataclass

from utils.errors import ConfigError, ValidationError
from utils.validators import validate_email, validate_github_username

PLACEHOLDER_GITHUB = {"your_actual_github_username", "your-github-username", "your-username"}
PLACEHOLDER_EMAIL = {"your-email@example.com"}
PLACEHOLDER_NAME = {"your name"}


@dataclass(frozen=True)
class DeveloperConfig:
    developer_name: str
    github_username: str
    email: str

    @property
    def is_placeholder(self) -> bool:
        """True while the template values have not been replaced with real ones."""
        return (self.github_username.lower() in PLACEHOLDER_GITHUB
                or self.email.lower() in PLACEHOLDER_EMAIL
                or self.developer_name.lower() in PLACEHOLDER_NAME)

    @classmethod
    def from_dict(cls, raw) -> "DeveloperConfig":
        """Validate configuration; raises :class:`ConfigError` for missing/invalid fields."""
        if not isinstance(raw, dict):
            raise ConfigError("Developer configuration must be a JSON object.")
        for key in ("developer_name", "github_username", "email"):
            value = raw.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(f"Developer configuration is missing '{key}'.")
        name = " ".join(raw["developer_name"].split())
        username = raw["github_username"].strip()
        try:
            email = validate_email(raw["email"])
            if username.lower() not in PLACEHOLDER_GITHUB:
                username = validate_github_username(username)
        except ValidationError as exc:
            raise ConfigError(f"Developer configuration problem: {exc}") from None
        return cls(developer_name=name, github_username=username, email=email)

    def to_dict(self) -> dict:
        return {"developer_name": self.developer_name, "github_username": self.github_username,
                "email": self.email}

    def footer_text(self) -> str:
        return f"Developer: {self.developer_name} | GitHub: {self.github_username} | Email: {self.email}"

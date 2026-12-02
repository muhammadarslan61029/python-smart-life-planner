"""Custom exception hierarchy for Smart Life Planner.

Every error that the application expects (bad user input, corrupted files,
missing records ...) derives from :class:`SmartPlannerError`, so user
interfaces can catch a single base class and show a friendly message instead
of crashing.
"""


class SmartPlannerError(Exception):
    """Base class for all expected application errors."""


class ValidationError(SmartPlannerError):
    """User input or an object's state failed validation."""


class DuplicateError(ValidationError):
    """A category, expense ID, budget or similar item already exists."""


class NotFoundError(SmartPlannerError):
    """A requested destination, expense, budget or trip does not exist."""


class DataError(SmartPlannerError):
    """Stored data is missing required fields, corrupted or unreadable."""


class ConfigError(SmartPlannerError):
    """Developer configuration is missing or invalid."""


class NotConfirmedError(SmartPlannerError):
    """An action that requires a confirmed plan/budget was attempted too early."""


class ReportGenerationError(SmartPlannerError):
    """A report (PDF) could not be generated."""

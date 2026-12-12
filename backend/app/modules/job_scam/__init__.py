"""Job Scam detector. Importing the package never contacts a provider or reads secrets."""

from app.modules.job_scam.detector import analyze

__all__ = ["analyze"]

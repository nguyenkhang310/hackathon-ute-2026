"""Job Scam detector. Importing the package never contacts a provider or reads secrets."""

from app.modules.job_scam.detector import analyze
from app.modules.job_scam.service import JobScamModule, make_context

__all__ = ["JobScamModule", "analyze", "make_context"]

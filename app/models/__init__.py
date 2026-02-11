"""
Database models for BCAI application.
"""

# Note: To avoid RuntimeWarning when running modules as scripts,
# we don't import submodules here. Import directly from the submodule:
# from app.models.models import Base, Entities, KPIs, SiteGrades

__all__ = [
    "Base",
    "Entities",
    "KPIs",
    "SiteGrades"
]

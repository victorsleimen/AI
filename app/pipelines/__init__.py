"""
Data pipelines for BCAI application.
"""

# Note: To avoid RuntimeWarning when running modules as scripts,
# we don't import submodules here. Import directly from the submodule:
# from app.pipelines.entities_pipeline import run_entities_pipeline
# from app.pipelines.kpis_pipeline import run_kpis_pipeline
# from app.pipelines.site_grades_pipeline import run_site_grades_pipeline

__all__ = [
    "run_entities_pipeline",
    "run_kpis_pipeline",
    "run_site_grades_pipeline"
]

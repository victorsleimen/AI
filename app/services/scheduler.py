from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from app.pipelines.entities_pipeline import run_entities_pipeline
from app.pipelines.kpis_pipeline import run_kpis_pipeline
from app.pipelines.site_grades_pipeline import run_site_grades_pipeline
from loguru import logger

# Global scheduler instance
scheduler = None

def get_scheduler():
    """Get or create the global scheduler instance."""
    global scheduler
    if scheduler is None:
        logger.info("Initializing background scheduler")
        scheduler = BackgroundScheduler()
    return scheduler

def schedule_pipeline():
    """Schedule the pipelines to run at midnight every day."""
    scheduler = get_scheduler()

    # Schedule the pipeline to run at midnight (00:00) every day
    trigger = CronTrigger(hour=0, minute=0)
    scheduler.add_job(run_entities_pipeline, trigger, id='entities_pipeline', replace_existing=True)
    scheduler.add_job(run_kpis_pipeline, trigger, id='kpis_pipeline', replace_existing=True)
    scheduler.add_job(run_site_grades_pipeline, trigger, id='site_grades_pipeline', replace_existing=True)
    logger.info("Pipeline jobs scheduled to run at midnight every day")

    return scheduler

def start_scheduler():
    """Start the background scheduler."""
    scheduler = schedule_pipeline()
    if not scheduler.running:
        scheduler.start()
        logger.info("Background scheduler started. Pipeline will run at midnight every day.")
    else:
        logger.info("Background scheduler is already running.")

def shutdown_scheduler():
    """Shutdown the background scheduler."""
    global scheduler
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=True)
        logger.info("Background scheduler shutdown complete.")
        scheduler = None

if __name__ == "__main__":
    logger.info("Starting scheduler execution in standalone mode")
    start_scheduler()
    try:
        # Keep the main thread alive
        import time
        while True:
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Received shutdown signal")
        shutdown_scheduler()

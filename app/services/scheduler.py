from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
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

def run_pipelines_in_order():
    """
    Run all pipelines in the following order:
    1. Entities pipeline (populates entities table)
    2. KPIs pipeline (depends on entities table)
    3. Site grades pipeline (depends on entities and kpis tables)
    """
    from app.pipelines.entities_pipeline import run_entities_pipeline
    from app.pipelines.kpis_pipeline import run_kpis_pipeline
    from app.pipelines.site_grades_pipeline import run_site_grades_pipeline
    
    logger.info("Starting scheduled pipeline execution in order")
    
    # Step 1: Run entities pipeline
    try:
        logger.info("Running entities pipeline...")
        entities_result = run_entities_pipeline()
        logger.info(f"Entities pipeline completed: {entities_result}")
    except Exception as e:
        logger.error(f"Entities pipeline failed: {str(e)}")
        # Don't continue if entities pipeline fails
        return
    
    # Step 2: Run KPIs pipeline (depends on entities)
    try:
        logger.info("Running KPIs pipeline...")
        kpis_result = run_kpis_pipeline()
        logger.info(f"KPIs pipeline completed: {kpis_result}")
    except Exception as e:
        logger.error(f"KPIs pipeline failed: {str(e)}")
        # Continue to site grades even if KPIs fails
    
    # Step 3: Run site grades pipeline (depends on entities and kpis)
    try:
        logger.info("Running site grades pipeline...")
        site_grades_result = run_site_grades_pipeline()
        logger.info(f"Site grades pipeline completed: {site_grades_result}")
    except Exception as e:
        logger.error(f"Site grades pipeline failed: {str(e)}")
    
    logger.info("Scheduled pipeline execution completed")

def schedule_pipeline():
    """Schedule the pipelines to run at midnight every day in the correct order."""
    scheduler = get_scheduler()

    # Schedule a single job that runs all pipelines in order
    trigger = CronTrigger(hour=0, minute=0)
    scheduler.add_job(run_pipelines_in_order, trigger, id='pipelines_ordered', replace_existing=True)
    logger.info("Pipeline jobs scheduled to run at midnight every day (in order: entities -> kpis -> site_grades)")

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

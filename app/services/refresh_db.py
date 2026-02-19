#!/usr/bin/env python
"""
Script to truncate and vacuum all tables in the target database.
"""
from app.core.config import settings
from sqlalchemy import create_engine, text
from loguru import logger

def refresh_database(force: bool = False):
    """Truncate and vacuum all tables in the target database."""
    if not force and not settings.debug:
        logger.warning("Attempted to refresh database in non-debug environment without force flag")
        confirm = input("Are you sure you want to TRUNCATE ALL TABLES? (y/N): ")
        if confirm.lower() != 'y':
            logger.info("Database refresh cancelled by user")
            return

    target_database_url = settings.target_database_url
    engine = create_engine(target_database_url)
    
    try:
        logger.info("Starting database refresh process")
        
        # Connect to the database and truncate all tables
        with engine.connect() as connection:
            # Truncate all tables
            logger.info("Truncating all tables")
            connection.execute(text("TRUNCATE TABLE entities, kpis, site_grades CASCADE;"))
            logger.info("Tables truncated successfully")
            connection.commit()
        
        # Vacuum the database using a separate connection
        logger.info("Vacuuming the database")
        connection = engine.raw_connection()
        try:
            connection.set_isolation_level(0)
            cursor = connection.cursor()
            cursor.execute("VACUUM FULL;")
            logger.info("Database vacuumed successfully")
        finally:
            cursor.close()
            connection.close()
        
        logger.info("Database refresh completed successfully")
    except Exception as e:
        logger.error(f"Error during database refresh: {str(e)}")
        raise e

if __name__ == "__main__":
    logger.info("Starting database refresh execution")
    refresh_database()
    logger.info("Database refresh execution completed")

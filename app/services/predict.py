# Import required libraries
import pandas as pd
import numpy as np
from app.core.config import settings
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report
from sqlalchemy import create_engine
from loguru import logger

# Step 1: Database connection
logger.info("Creating database engine for prediction service")
engine = create_engine(settings.source_database_url)

# Step 2: Data extraction
def fetch_data():
    logger.info("Fetching data from database")
    query = """
    SELECT ni.item_id, ni.power_voltage, ni.humidity_tolerance,
           ni.last_maintenance_date, ml.maintenance_date, ml.outcome
    FROM network_items ni
    LEFT JOIN maintenance_logs ml ON ni.item_id = ml.item_id;
    """
    try:
        data = pd.read_sql(query, engine)
        logger.info(f"Retrieved {len(data)} rows from database")
        return data
    except Exception as e:
        logger.error(f"Error fetching data: {str(e)}")
        raise e

# Step 3: Preprocessing
def preprocess_data(df):
    logger.info("Preprocessing data")
    try:
        df['last_maintenance_date'] = pd.to_datetime(df['last_maintenance_date'])
        df['maintenance_date'] = pd.to_datetime(df['maintenance_date'])
        df['time_since_last_maintenance'] = (df['maintenance_date'] - df['last_maintenance_date']).dt.days
        df = df.drop(columns=['maintenance_date', 'last_maintenance_date'])
        df = df.dropna()
        logger.info(f"Data preprocessing completed. Final shape: {df.shape}")
        return df
    except Exception as e:
        logger.error(f"Error during data preprocessing: {str(e)}")
        raise e

# Step 4: Model training
def train_model(data):
    logger.info("Training model")
    try:
        X = data.drop(columns=['outcome'])
        y = data['outcome']
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        model = RandomForestClassifier(random_state=42)
        model.fit(X_train, y_train)
        predictions = model.predict(X_test)
        report = classification_report(y_test, predictions)
        logger.info(f"Model training completed. Classification report:\n{report}")
        return model
    except Exception as e:
        logger.error(f"Error during model training: {str(e)}")
        raise e

# Step 5: Prediction
def predict_item_status(model, new_data):
    logger.info("Making predictions")
    try:
        predictions = model.predict(new_data)
        logger.info(f"Predictions completed. Shape: {predictions.shape}")
        return predictions
    except Exception as e:
        logger.error(f"Error during prediction: {str(e)}")
        raise e

# Main execution
if __name__ == '__main__':
    logger.info("Starting prediction service")
    try:
        data = fetch_data()
        processed_data = preprocess_data(data)
        model = train_model(processed_data)
        # Example prediction
        new_data = processed_data.iloc[:1, :-1]  # Replace with actual data
        predictions = predict_item_status(model, new_data)
        logger.info(f"Prediction service completed successfully. Sample prediction: {predictions}")
    except Exception as e:
        logger.error(f"Prediction service failed: {str(e)}")
        raise e

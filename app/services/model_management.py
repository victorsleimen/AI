import os
import joblib
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, List
from dataclasses import dataclass, asdict, field
from loguru import logger

@dataclass
class ModelMetadata:
    """Metadata for a machine learning model."""
    model_name: str
    version: str
    model_type: str
    training_date: str
    description: str
    hyperparameters: Dict[str, Any] = field(default_factory=dict)
    metrics: Dict[str, Any] = field(default_factory=dict)

class ModelManager:
    """
    Manages the lifecycle of machine learning models.
    Handles serialization, versioning, and metadata storage.
    """
    
    def __init__(self, base_models_dir: str = "ml_models"):
        self.base_dir = Path(base_models_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"ModelManager initialized with base directory: {self.base_dir}")

    def _get_model_path(self, model_name: str, category: str, version: str) -> Path:
        """Construct the path to the model directory."""
        return self.base_dir / category / model_name / version

    def save_model(
        self, 
        model: Any, 
        model_name: str, 
        category: str, 
        version: str, 
        metadata: ModelMetadata
    ) -> Tuple[bool, str]:
        """
        Save a model and its metadata to the filesystem.
        """
        model_dir = self._get_model_path(model_name, category, version)
        model_dir.mkdir(parents=True, exist_ok=True)
        
        model_path = model_dir / "model.joblib"
        metadata_path = model_dir / "metadata.json"
        
        try:
            # Save model
            joblib.dump(model, model_path)
            
            # Save metadata
            with open(metadata_path, "w") as f:
                json.dump(asdict(metadata), f, indent=4)
                
            logger.info(f"Model {model_name} v{version} saved to {model_dir}")
            return True, str(model_dir)
        except Exception as e:
            logger.error(f"Failed to save model {model_name}: {str(e)}")
            return False, str(e)

    def load_model(
        self, 
        model_name: str, 
        category: str, 
        version: str = "latest"
    ) -> Tuple[Optional[Any], Optional[ModelMetadata]]:
        """
        Load a model and its metadata from the filesystem.
        """
        category_dir = self.base_dir / category / model_name
        
        if not category_dir.exists():
            logger.error(f"Model directory not found: {category_dir}")
            return None, None
            
        if version == "latest":
            # Get the latest version directory
            versions = [d.name for d in category_dir.iterdir() if d.is_dir()]
            if not versions:
                logger.error(f"No versions found for model {model_name}")
                return None, None
            version = sorted(versions)[-1]
            
        model_dir = category_dir / version
        model_path = model_dir / "model.joblib"
        metadata_path = model_dir / "metadata.json"
        
        if not model_path.exists():
            logger.error(f"Model file not found: {model_path}")
            return None, None
            
        try:
            # Load model
            model = joblib.load(model_path)
                
            # Load metadata
            metadata = None
            if metadata_path.exists():
                with open(metadata_path, "r") as f:
                    meta_dict = json.load(f)
                    metadata = ModelMetadata(**meta_dict)
                    
            logger.info(f"Model {model_name} v{version} loaded from {model_dir}")
            return model, metadata
        except Exception as e:
            logger.error(f"Failed to load model {model_name}: {str(e)}")
            return None, None

    def list_models(self, category: Optional[str] = None) -> Dict[str, List[str]]:
        """List available models and their versions."""
        result = {}
        
        search_dir = self.base_dir
        if category:
            search_dir = self.base_dir / category
            
        if not search_dir.exists():
            return {}
            
        # If searching by category
        if category:
            for model_dir in search_dir.iterdir():
                if model_dir.is_dir():
                    versions = [v.name for v in model_dir.iterdir() if v.is_dir()]
                    if versions:
                        result[model_dir.name] = sorted(versions)
        else:
            # Search all categories
            for cat_dir in self.base_dir.iterdir():
                if cat_dir.is_dir():
                    for model_dir in cat_dir.iterdir():
                        if model_dir.is_dir():
                            versions = [v.name for v in model_dir.iterdir() if v.is_dir()]
                            if versions:
                                result[f"{cat_dir.name}/{model_dir.name}"] = sorted(versions)
                                
        return result

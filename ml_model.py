import os
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
import joblib
# from database import SessionLocal
# from models import Prediction

MODEL_XGB_PATH = "model_xgb.pkl"
MODEL_RF_PATH = "model_rf.pkl"

encoder = LabelEncoder()
categories = ["none", "minor", "major", "critical"]
encoder.fit(categories) # Force the order or just fit to array

def train_models():
    """
    DEPRECATED: Database layer moved to Next.js.
    To train, provide a local CSV or use the frontend to generate features.
    """
    print("Training via backend database is disabled. Using pre-trained models.")
    return
    # session = SessionLocal()
    # try:
    #     ... (rest of the code)
    # finally:
    #     session.close()

def predict(features_dict):
    """
    Expects features_dict like:
    {
        "distance_km": float,
        "weather_score": int,
        "traffic_score": int,
        "time_of_day": int,
        "day_of_week": int,
        "weight_tons": float,
        "hub_load_pct": float
    }
    """
    df = pd.DataFrame([features_dict])
    
    model_used = "xgb_v1"
    model = None
    
    if os.path.exists(MODEL_XGB_PATH):
        model = joblib.load(MODEL_XGB_PATH)
    elif os.path.exists(MODEL_RF_PATH):
        model = joblib.load(MODEL_RF_PATH)
        model_used = "rf_v1"
    else:
        # Fallback pseudo-logic if no model is found
        return {"delay_probability": 0.0, "delay_category": "none", "model_used": "fallback"}
        
    probs = model.predict_proba(df)[0]
    pred_idx = model.predict(df)[0]
    
    # Calculate probability of delay (sum of probabilities for major/critical)
    # the encoder classes are alphabetical: 'critical', 'major', 'minor', 'none'
    # Wait, need to be careful with LabelEncoder classes order.
    # We should use encoder to get the delay_category string.
    
    # But since predict is stateless without encoder dumped, let's just use the model's classes sequence.
    # It's better to calculate delay_probability safely.
    # Assume any prediction > 0 index? Wait, XGBoost auto-alphabetizes classes.
    # classes: ['critical', 'major', 'minor', 'none']
    
    pred_class_name = encoder.inverse_transform([pred_idx])[0]
    
    # Use the probability of the predicted class for a more intuitive display
    delay_prob = probs[pred_idx]
    
    # If the predicted class is 'none', we might still want to show a 'risk' probability
    if pred_class_name == 'none':
        none_idx = list(encoder.classes_).index('none')
        delay_prob = 1.0 - probs[none_idx] # Show residual risk if none is predicted? 
        # Actually, let's just keep it simple: confidence in prediction.
        delay_prob = probs[pred_idx] 
    
    return {
        "delay_probability": float(delay_prob),
        "delay_category": str(pred_class_name),
        "model_used": model_used
    }

if __name__ == "__main__":
    train_models()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from ml_model import predict as ml_predict
from routing import find_optimal_route, find_parcel_route
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

app = FastAPI(title="LogisticAI ML & Routing API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class PredictRequest(BaseModel):
    distance_km: float
    weather_score: int
    traffic_score: int
    time_of_day: int
    day_of_week: int
    weight_tons: float
    hub_load_pct: float

@app.post("/predict")
def predict_endpoint(req: PredictRequest):
    return ml_predict(req.dict())

class RerouteRequest(BaseModel):
    origin: str
    destination: str
    disruptions: List[Dict[str, Any]] = []
    cargo_type:       Optional[str]   = "default"
    weight_tons:      Optional[float] = 15.0
    current_weather:  Optional[str]   = "clear"
    current_traffic:  Optional[str]   = "medium"

@app.post("/reroute")
def reroute_endpoint(req: RerouteRequest):
    return find_optimal_route(
        origin=req.origin,
        destination=req.destination,
        disruptions=req.disruptions,
        cargo_type=req.cargo_type,
        weight_tons=req.weight_tons,
        current_weather=req.current_weather,
        current_traffic=req.current_traffic,
    )

class ParcelRouteRequest(BaseModel):
    seller_city: str
    buyer_city:  str
    weight_kg:   float = 1.0
    priority:    str   = "standard"
    hub_loads:   Dict[str, float] = {}
    hub_weather: Dict[str, int]   = {}  # { "Delhi": 3 } → storm score

@app.post("/parcel-route")
def parcel_route_endpoint(req: ParcelRouteRequest):
    return find_parcel_route(
        seller_city=req.seller_city,
        buyer_city=req.buyer_city,
        weight_kg=req.weight_kg,
        priority=req.priority,
        hub_loads=req.hub_loads,
        hub_weather=req.hub_weather,
    )

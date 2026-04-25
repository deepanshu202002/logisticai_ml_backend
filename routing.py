import heapq
import datetime as _dt
try:
    from ml_model import predict as _ml_predict
except Exception:
    _ml_predict = None

# ─────────────────────────────────────────────────────────────
# EXPANDED ROAD GRAPH — 20 cities (km between hubs)
# ─────────────────────────────────────────────────────────────
ROAD_GRAPH = {
    "Delhi":          {"Agra": 200, "Jaipur": 280, "Chandigarh": 250, "Lucknow": 550, "Bhopal": 770, "Patna": 1000},
    "Agra":           {"Delhi": 200, "Jaipur": 240, "Lucknow": 350, "Mumbai": 1200, "Bhopal": 540},
    "Jaipur":         {"Delhi": 280, "Agra": 240, "Ahmedabad": 650, "Chandigarh": 520, "Bhopal": 560, "Indore": 490},
    "Chandigarh":     {"Delhi": 250, "Jaipur": 520},
    "Lucknow":        {"Agra": 350, "Delhi": 550, "Kolkata": 980, "Hyderabad": 1200, "Patna": 535, "Bhopal": 620},
    "Mumbai":         {"Agra": 1200, "Pune": 150, "Ahmedabad": 530, "Chennai": 1340, "Surat": 290, "Indore": 590},
    "Pune":           {"Mumbai": 150, "Bangalore": 840, "Hyderabad": 560, "Ahmedabad": 665, "Indore": 540, "Nagpur": 710},
    "Ahmedabad":      {"Mumbai": 530, "Jaipur": 650, "Pune": 665, "Surat": 265, "Indore": 260},
    "Surat":          {"Ahmedabad": 265, "Mumbai": 290},
    "Indore":         {"Ahmedabad": 260, "Mumbai": 590, "Pune": 540, "Bhopal": 190, "Jaipur": 490, "Nagpur": 470},
    "Bhopal":         {"Delhi": 770, "Agra": 540, "Lucknow": 620, "Ahmedabad": 490, "Indore": 190, "Nagpur": 355, "Jaipur": 560},
    "Nagpur":         {"Bhopal": 355, "Pune": 710, "Hyderabad": 500, "Kolkata": 1100, "Indore": 470},
    "Bangalore":      {"Pune": 840, "Chennai": 350, "Hyderabad": 570, "Kochi": 570},
    "Chennai":        {"Bangalore": 350, "Mumbai": 1340, "Hyderabad": 630, "Kochi": 685, "Visakhapatnam": 790},
    "Hyderabad":      {"Bangalore": 570, "Chennai": 630, "Pune": 560, "Lucknow": 1200, "Kolkata": 1500, "Nagpur": 500, "Visakhapatnam": 620},
    "Kochi":          {"Bangalore": 570, "Chennai": 685},
    "Kolkata":        {"Lucknow": 980, "Hyderabad": 1500, "Patna": 600, "Bhubaneswar": 440, "Nagpur": 1100, "Visakhapatnam": 1100},
    "Patna":          {"Lucknow": 535, "Kolkata": 600, "Delhi": 1000},
    "Bhubaneswar":    {"Kolkata": 440, "Visakhapatnam": 450},
    "Visakhapatnam":  {"Hyderabad": 620, "Bhubaneswar": 450, "Kolkata": 1100, "Chennai": 790},
}

# ─────────────────────────────────────────────────────────────
# COST CONSTANTS
# ─────────────────────────────────────────────────────────────
FUEL_COST_PER_KM      = 8.5    # ₹ per km (diesel truck, avg)
TOLL_COST_PER_KM      = 1.5    # ₹ per km (NH highway tolls)
DRIVER_COST_PER_HOUR  = 150    # ₹ per hour (driver wage)
BASE_SPEED_KMH        = 60     # km/h on clear highway

# Cargo-type → delay penalty ₹ per hour stuck/delayed
CARGO_DELAY_COST = {
    "Perishables":     3500,
    "Pharmaceuticals": 3000,
    "Electronics":     2000,
    "FMCG":            1500,
    "Auto Parts":      1000,
    "Textiles":         600,
    "Industrial Goods": 500,
    "Machinery":        400,
    "default":          800,
}

# Weather and traffic slow-down factors (fraction of normal speed)
WEATHER_SPEED_FACTOR  = {"clear": 1.0, "rain": 0.80, "heavy_rain": 0.60, "storm": 0.30}
TRAFFIC_SPEED_FACTOR  = {"low":   1.0, "medium": 0.75, "high": 0.50, "blocked": 0.10}

# When rerouting, the NEW path goes through clear conditions unless otherwise known
REROUTE_WEATHER  = "clear"
REROUTE_TRAFFIC  = "medium"


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────

def effective_speed(weather: str, traffic: str) -> float:
    wf = WEATHER_SPEED_FACTOR.get(weather, 1.0)
    tf = TRAFFIC_SPEED_FACTOR.get(traffic, 1.0)
    return BASE_SPEED_KMH * wf * tf


def travel_time_hours(distance_km: float, weather: str, traffic: str) -> float:
    spd = effective_speed(weather, traffic)
    return distance_km / spd if spd > 0 else float('inf')


def route_cost_inr(distance_km: float, time_hours: float, cargo_type: str, weight_tons: float) -> dict:
    """
    Full ₹ cost breakdown for a route segment.
    Heavier trucks use proportionally more fuel (simplified linear).
    """
    weight_factor = 1.0 + (weight_tons - 15) * 0.01   # ±1% per ton above/below 15t
    weight_factor = max(0.8, min(weight_factor, 1.5))

    fuel   = distance_km * FUEL_COST_PER_KM * weight_factor
    toll   = distance_km * TOLL_COST_PER_KM
    driver = time_hours  * DRIVER_COST_PER_HOUR
    delay_rate = CARGO_DELAY_COST.get(cargo_type, CARGO_DELAY_COST["default"])
    delay  = time_hours  * delay_rate

    total = fuel + toll + driver + delay

    return {
        "fuel_inr":    round(fuel,   2),
        "toll_inr":    round(toll,   2),
        "driver_inr":  round(driver, 2),
        "delay_inr":   round(delay,  2),
        "total_inr":   round(total,  2),
    }


# ─────────────────────────────────────────────────────────────
# COST-AWARE DIJKSTRA
# edge weight = ₹ cost per km (fuel+toll) × weather/traffic multiplier
# Blocked edges get infinite cost → forces true avoidance
# ─────────────────────────────────────────────────────────────

def dijkstra_cost(
    graph,
    start: str,
    end: str,
    blocked_edges: list,
    weather: str = "clear",
    traffic: str = "medium",
    weight_tons: float = 15.0,
):
    """
    Finds the minimum-COST path (not minimum-distance).
    Edge cost = (fuel + toll) per km adjusted for weight × distance
                + driver cost for time taken on that edge.
    Blocked edges are truly infinite (hard avoid, not 10× penalty).
    """
    blocked_set = set()
    for u, v in blocked_edges:
        blocked_set.add((u, v))
        blocked_set.add((v, u))

    cost_per_km = FUEL_COST_PER_KM * (1.0 + (weight_tons - 15) * 0.01) + TOLL_COST_PER_KM
    spd = effective_speed(weather, traffic)

    def edge_cost(distance_km: float) -> float:
        time_h = distance_km / spd if spd > 0 else float('inf')
        return distance_km * cost_per_km + time_h * DRIVER_COST_PER_HOUR

    dist_cost = {node: float('inf') for node in graph}
    dist_km   = {node: 0.0         for node in graph}
    previous  = {node: None        for node in graph}
    dist_cost[start] = 0.0
    pq = [(0.0, start)]

    while pq:
        cur_cost, cur_node = heapq.heappop(pq)
        if cur_cost > dist_cost[cur_node]:
            continue
        if cur_node == end:
            break

        for neighbor, km in graph[cur_node].items():
            if (cur_node, neighbor) in blocked_set:
                continue                              # hard block — skip entirely
            c = cur_cost + edge_cost(km)
            if c < dist_cost[neighbor]:
                dist_cost[neighbor] = c
                dist_km[neighbor]   = dist_km[cur_node] + km
                previous[neighbor]  = cur_node
                heapq.heappush(pq, (c, neighbor))

    if dist_cost[end] == float('inf'):
        return None                                   # no path found

    # Reconstruct path
    path = []
    cur = end
    actual_km = 0.0
    while cur is not None:
        path.insert(0, cur)
        prev = previous[cur]
        if prev is not None:
            actual_km += graph[prev][cur]
        cur = prev

    return {"path": path, "distance_km": round(actual_km, 2)}


# ─────────────────────────────────────────────────────────────
# MAIN PUBLIC FUNCTION
# ─────────────────────────────────────────────────────────────

def find_optimal_route(
    origin: str,
    destination: str,
    disruptions: list = [],
    cargo_type: str = "default",
    weight_tons: float = 15.0,
    current_weather: str = "clear",
    current_traffic: str = "medium",
) -> dict:
    """
    Returns cost-aware routing decision.

    disruptions = [{"edge": ["Delhi","Agra"], "reason": "storm"}]

    Response shape:
    {
        "primary":   { path, distance_km, estimated_time_hours, cost_breakdown, weather, traffic },
        "baseline":  { same as above — original route cost including storm conditions },
        "alternatives": [...],
        "disruptions_avoided": [...],
        "recommendation": "reroute" | "continue" | "wait",
        "cost_saving_inr": float,
        "cost_saving_pct": float,
    }
    """
    blocked_edges = []
    for d in disruptions:
        if "edge" in d:
            e = d["edge"]
            blocked_edges.append((e[0], e[1]))

    # ── 1. BASELINE: original route under current (possibly bad) conditions ──
    baseline_path = dijkstra_cost(
        ROAD_GRAPH, origin, destination,
        blocked_edges=[],               # no blocks — find natural shortest
        weather=current_weather,
        traffic=current_traffic,
        weight_tons=weight_tons,
    )

    if baseline_path is None:
        return {"error": f"No path found between {origin} and {destination}"}

    baseline_dist   = baseline_path["distance_km"]
    baseline_time   = travel_time_hours(baseline_dist, current_weather, current_traffic)
    baseline_cost   = route_cost_inr(baseline_dist, baseline_time, cargo_type, weight_tons)

    baseline_result = {
        "path":                  baseline_path["path"],
        "distance_km":           baseline_dist,
        "estimated_time_hours":  round(baseline_time, 2),
        "weather":               current_weather,
        "traffic":               current_traffic,
        "cost_breakdown":        baseline_cost,
    }

    # ── 2. If no disruptions — return baseline as primary ──
    if not blocked_edges:
        return {
            "primary":             baseline_result,
            "baseline":            baseline_result,
            "alternatives":        [],
            "disruptions_avoided": [],
            "recommendation":      "continue",
            "cost_saving_inr":     0,
            "cost_saving_pct":     0,
        }

    # ── 3. REROUTED: alternative path avoiding disruptions (clear weather assumed) ──
    rerouted_path = dijkstra_cost(
        ROAD_GRAPH, origin, destination,
        blocked_edges=blocked_edges,
        weather=REROUTE_WEATHER,
        traffic=REROUTE_TRAFFIC,
        weight_tons=weight_tons,
    )

    if rerouted_path is None:
        # No alternate — must take original despite disruptions
        return {
            "primary":             baseline_result,
            "baseline":            baseline_result,
            "alternatives":        [],
            "disruptions_avoided": [],
            "recommendation":      "wait",
            "cost_saving_inr":     0,
            "cost_saving_pct":     0,
        }

    rerouted_dist = rerouted_path["distance_km"]
    rerouted_time = travel_time_hours(rerouted_dist, REROUTE_WEATHER, REROUTE_TRAFFIC)
    rerouted_cost = route_cost_inr(rerouted_dist, rerouted_time, cargo_type, weight_tons)

    rerouted_result = {
        "path":                 rerouted_path["path"],
        "distance_km":          rerouted_dist,
        "estimated_time_hours": round(rerouted_time, 2),
        "weather":              REROUTE_WEATHER,
        "traffic":              REROUTE_TRAFFIC,
        "cost_breakdown":       rerouted_cost,
    }

    # ── 4. DECISION: reroute only if cheaper ──
    saving_inr = baseline_cost["total_inr"] - rerouted_cost["total_inr"]
    saving_pct = (saving_inr / baseline_cost["total_inr"] * 100) if baseline_cost["total_inr"] > 0 else 0

    if saving_inr > 0:
        recommendation = "reroute"
        primary        = rerouted_result
        alternatives   = [baseline_result]
    else:
        # Reroute is MORE expensive — stick to original despite disruption
        recommendation = "continue"
        primary        = baseline_result
        alternatives   = [rerouted_result]

    disruptions_avoided = [d["reason"] for d in disruptions] if recommendation == "reroute" else []

    return {
        "primary":             primary,
        "baseline":            baseline_result,
        "alternatives":        alternatives,
        "disruptions_avoided": list(set(disruptions_avoided)),
        "recommendation":      recommendation,
        "cost_saving_inr":     round(saving_inr, 2),
        "cost_saving_pct":     round(saving_pct, 1),
    }


# ═════════════════════════════════════════════════════════════
# PARCEL ROUTING ENGINE
# Routes a package seller_city → buyer_city through hub chain
# ═════════════════════════════════════════════════════════════

# Cities that have physical hub infrastructure
PARCEL_HUB_CITIES = frozenset([
    "Delhi", "Mumbai", "Bangalore", "Chennai", "Hyderabad",
    "Jaipur", "Surat", "Indore", "Bhopal", "Nagpur",
    "Kochi", "Patna", "Bhubaneswar", "Visakhapatnam",
    "Kolkata", "Pune", "Ahmedabad",
])

# ── Pricing: slab model ────────────────────────────────────────
# 1kg price = FIRST_KG_BASE + (distance × PER_KM_FEE)  → stays < ₹100
# each extra kg = +EXTRA_KG_FEE  (₹35 per kg)
# express = total × EXPRESS_MULT
FIRST_KG_BASE       = 45.0   # ₹ flat fee for first kg
PER_KM_FEE          = 0.025  # ₹ per km (distance component)
EXTRA_KG_FEE        = 35.0   # ₹ per kg beyond the first
EXPRESS_MULT        = 1.40   # express costs 40% more than standard
HUB_HANDLING_FEE_INR= 10     # ₹ per intermediate hub stop (sorting/loading)
# ───────────────────────────────────────────────────────────────
HUB_PROCESSING_HRS    = 2.0    # hours sorting + loading per hub stop
HUB_OVERLOAD_DELAY_HRS = 4.0   # extra hours if hub capacity >= threshold
HUB_CAPACITY_THRESHOLD = 0.90  # 90% = overloaded
PARCEL_TRUCK_SPEED_KMH = 60.0  # km/h


def _dijkstra_all(graph: dict, start: str) -> dict:
    """Dijkstra returning shortest distance from start to all nodes."""
    dist = {n: float("inf") for n in graph}
    dist[start] = 0
    pq = [(0, start)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, w in graph[u].items():
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist


def _build_parcel_hub_graph() -> dict:
    """
    Pre-compute direct road distances between all hub cities.
    Non-hub cities (Agra, Lucknow, etc.) act as transparent road relays.
    """
    hub_graph = {c: {} for c in PARCEL_HUB_CITIES if c in ROAD_GRAPH}
    for city in hub_graph:
        all_dist = _dijkstra_all(ROAD_GRAPH, city)
        for other in hub_graph:
            if other != city and all_dist[other] < float("inf"):
                hub_graph[city][other] = round(all_dist[other], 1)
    return hub_graph


PARCEL_HUB_GRAPH = _build_parcel_hub_graph()


def _k_shortest_hub_paths(start: str, end: str, K: int, blocked: set) -> list:
    """
    Find K shortest paths in PARCEL_HUB_GRAPH.
    blocked = hub cities to skip (overloaded), never blocks start or end.
    Returns list of (path_list, total_km).
    """
    heap   = [(0.0, [start])]   # (cost_km, path)
    found  = []
    seen   = set()

    while heap and len(found) < K:
        cost, path = heapq.heappop(heap)
        node = path[-1]

        if node == end:
            key = tuple(path)
            if key not in seen:
                seen.add(key)
                found.append((path, cost))
            continue

        for nbr, dist in PARCEL_HUB_GRAPH.get(node, {}).items():
            if nbr in path:               # no cycles
                continue
            if nbr in blocked and nbr not in (start, end):
                continue                  # skip overloaded hub
            heapq.heappush(heap, (cost + dist, path + [nbr]))

    return found


def find_parcel_route(
    seller_city:  str,
    buyer_city:   str,
    weight_kg:    float,
    priority:     str,          # "express" | "standard"
    hub_loads:    dict,         # { "Delhi": 0.95, "Mumbai": 0.60, ... }
    hub_weather:  dict = {},    # { "Delhi": 3 } → storm; 0=clear,1=rain,2=heavy,3=storm
) -> dict:
    """
    Find optimal parcel routes seller_city → buyer_city.
    express  → minimise time  (avoid overloaded hubs hard)
    standard → minimise cost  (penalise overloaded hubs but don't skip)

    Returns:
    {
      "routes": [
        {
          "path": ["Delhi","Nagpur","Hyderabad"],
          "distance_km": 1070,
          "estimated_hours": 21.8,
          "hub_stops": 1,
          "cost_breakdown": { freight_inr, handling_inr, total_inr },
          "skipped_hubs": [...],
          "rank_label": "Fastest" | "Cheapest" | "Balanced"
        }, ...
      ],
      "overloaded_hubs": [...],
      "priority": "express"
    }
    """
    if seller_city not in PARCEL_HUB_GRAPH:
        return {"error": f"{seller_city} is not a hub city"}
    if buyer_city not in PARCEL_HUB_GRAPH:
        return {"error": f"{buyer_city} is not a hub city"}
    if seller_city == buyer_city:
        return {"error": "Seller and buyer are in the same city"}

    overloaded = {
        city for city, load in hub_loads.items()
        if load >= HUB_CAPACITY_THRESHOLD
    }

    # For express: hard-block overloaded intermediate hubs
    # For standard: no blocking (cost penalty added later)
    blocked = overloaded if priority == "express" else set()

    raw_paths = _k_shortest_hub_paths(seller_city, buyer_city, K=4, blocked=blocked)

    if not raw_paths:
        # Fallback: try without blocking
        raw_paths = _k_shortest_hub_paths(seller_city, buyer_city, K=4, blocked=set())
        if not raw_paths:
            return {"error": f"No route found between {seller_city} and {buyer_city}"}

    def score_path(path, total_km):
        intermediate = path[1:-1]
        hub_stops    = len(intermediate)

        # Time
        transit_hrs  = total_km / PARCEL_TRUCK_SPEED_KMH
        handling_hrs = hub_stops * HUB_PROCESSING_HRS
        overload_hrs = sum(HUB_OVERLOAD_DELAY_HRS for h in intermediate if h in overloaded)
        total_hrs    = transit_hrs + handling_hrs + overload_hrs

        # Cost — slab model
        # Base: ₹45 flat + ₹0.025/km (distance) for first kg
        # Extra weight: ₹35 per kg beyond first
        base_freight = FIRST_KG_BASE + (total_km * PER_KM_FEE)
        extra_weight = max(0, weight_kg - 1)
        freight_inr  = base_freight + (extra_weight * EXTRA_KG_FEE)
        if priority == "express":
            freight_inr *= EXPRESS_MULT
        handling_inr = hub_stops * HUB_HANDLING_FEE_INR
        overload_pen = sum(15 for h in intermediate if h in overloaded)
        total_inr    = freight_inr + handling_inr + overload_pen

        skipped = [h for h in overloaded if h not in path]

        # ── ML delay risk ──────────────────────────────────────────
        # Run XGBoost predict for each leg, take worst-case leg risk
        delay_prob = 0.0
        delay_cat  = "none"
        if _ml_predict is not None:
            now = _dt.datetime.now()
            for i in range(len(path) - 1):
                src, dst = path[i], path[i + 1]
                leg_km   = PARCEL_HUB_GRAPH.get(src, {}).get(dst, 500.0)
                hub_load = hub_loads.get(dst, 0.4)
                try:
                    pred = _ml_predict({
                        "distance_km":   leg_km,
                        "weather_score": hub_weather.get(dst, 0),  # live hub weather
                        "traffic_score": 2 if hub_weather.get(dst, 0) >= 3 else 1,  # storm → traffic blocked
                        "time_of_day":   now.hour,
                        "day_of_week":   now.weekday(),
                        "weight_tons":   min(weight_kg, 30),
                        "hub_load_pct":  hub_load,
                    })
                    if pred["delay_probability"] > delay_prob:
                        delay_prob = pred["delay_probability"]
                        delay_cat  = pred["delay_category"]
                except Exception:
                    pass
        # ───────────────────────────────────────────────────────────

        return {
            "path":            path,
            "distance_km":     round(total_km, 1),
            "estimated_hours": round(total_hrs, 1),
            "hub_stops":       hub_stops,
            "cost_breakdown": {
                "freight_inr":  round(freight_inr,  2),
                "handling_inr": round(handling_inr, 2),
                "total_inr":    round(total_inr,    2),
            },
            "skipped_hubs":    skipped,
            "delay_risk": {
                "probability":  round(delay_prob, 3),
                "category":     delay_cat,
            },
            "time_score":      total_hrs,
            "cost_score":      total_inr,
        }

    scored = [score_path(p, km) for p, km in raw_paths]

    # Remove duplicates by path
    seen_paths = set()
    unique = []
    for r in scored:
        key = tuple(r["path"])
        if key not in seen_paths:
            seen_paths.add(key)
            unique.append(r)

    # Sort
    if priority == "express":
        unique.sort(key=lambda x: x["time_score"])
    else:
        unique.sort(key=lambda x: x["cost_score"])

    # Label top 3
    labels = ["Fastest", "Cheapest", "Balanced"]
    for i, r in enumerate(unique[:3]):
        r["rank_label"] = labels[i] if i < len(labels) else f"Option {i+1}"
        del r["time_score"]
        del r["cost_score"]

    return {
        "routes":          unique[:3],
        "overloaded_hubs": list(overloaded),
        "priority":        priority,
    }

from models import Truck, Hub, Package, Rider, Zone, Alert
from datetime import datetime

def detect_all_disruptions(db_session, auto_save=True):
    alerts = []
    
    trucks = db_session.query(Truck).all()
    for truck in trucks:
        if truck.delay_minutes > 240:
            alerts.append(Alert(
                severity="critical",
                entity_type="truck",
                entity_id=truck.id,
                alert_type="delay",
                message=f"Truck {truck.id} delayed {truck.delay_minutes}min on {truck.origin}→{truck.destination}"
            ))
        elif truck.delay_minutes > 120:
            alerts.append(Alert(
                severity="warning",
                entity_type="truck",
                entity_id=truck.id,
                alert_type="delay",
                message=f"Truck {truck.id} delayed {truck.delay_minutes}min on {truck.origin}→{truck.destination}"
            ))

        if truck.weather_condition == "storm":
            alerts.append(Alert(
                severity="critical",
                entity_type="truck",
                entity_id=truck.id,
                alert_type="weather",
                message=f"Storm alert on {truck.origin}→{truck.destination} route. Reroute recommended."
            ))

        if truck.traffic_level == "blocked":
            alerts.append(Alert(
                severity="critical",
                entity_type="truck",
                entity_id=truck.id,
                alert_type="reroute",
                message=f"Route blocked for {truck.id}. Auto rerouting available."
            ))

    hubs = db_session.query(Hub).all()
    for hub in hubs:
        load_pct = hub.current_load / hub.capacity if hub.capacity > 0 else 0
        if load_pct > 0.95:
            alerts.append(Alert(
                severity="critical",
                entity_type="hub",
                entity_id=hub.id,
                alert_type="overload",
                message=f"Hub {hub.city} at {int(load_pct*100)}% capacity. Immediate diversion needed."
            ))
        elif load_pct > 0.85:
            alerts.append(Alert(
                severity="warning",
                entity_type="hub",
                entity_id=hub.id,
                alert_type="overload",
                message=f"Hub {hub.city} at {int(load_pct*100)}% capacity. Monitor closely."
            ))

    packages = db_session.query(Package).filter(Package.status == "stuck").all()
    for pkg in packages:
        if pkg.stuck_hours > 6:
            alerts.append(Alert(
                severity="critical",
                entity_type="package",
                entity_id=pkg.id,
                alert_type="delay",
                message=f"Package {pkg.id} stuck for {pkg.stuck_hours}hrs at {pkg.current_hub}"
            ))
        elif pkg.stuck_hours > 3:
            alerts.append(Alert(
                severity="warning",
                entity_type="package",
                entity_id=pkg.id,
                alert_type="delay",
                message=f"Package {pkg.id} stuck for {pkg.stuck_hours}hrs at {pkg.current_hub}"
            ))

    zones = db_session.query(Zone).all()
    for zone in zones:
        if zone.avg_delivery_minutes > 20:
            alerts.append(Alert(
                severity="critical",
                entity_type="zone",
                entity_id=zone.id,
                alert_type="delay",
                message=f"Zone {zone.name} avg delivery {zone.avg_delivery_minutes}min. Rider rebalance needed."
            ))
        if zone.available_riders < 2 and zone.active_orders > 20:
            alerts.append(Alert(
                severity="critical",
                entity_type="zone",
                entity_id=zone.id,
                alert_type="overload",
                message=f"Zone {zone.name} critically understaffed: {zone.available_riders} riders for {zone.active_orders} orders"
            ))

    if auto_save:
        for alert in alerts:
            db_session.add(alert)
        db_session.commit()
    
    return [
        {
            "id": a.id,
            "severity": a.severity,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "alert_type": a.alert_type,
            "message": a.message,
            "resolved": a.resolved,
        }
        for a in alerts
    ]

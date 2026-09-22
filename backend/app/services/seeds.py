from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import FaultType, Scenario, ServiceDependency, ServiceMode


SEED_DATA = [
    {
        "key": "payment",
        "name": "Payment",
        "description": "Card authorization and payment processing dependency.",
        "real_base_url": "https://httpbin.org/anything",
        "scenarios": [
            ("success", "Payment Success", 200, 120, {"status": "APPROVED", "authorizationCode": "AUTH-12345"}, FaultType.NONE),
            ("decline", "Payment Decline", 402, 80, {"status": "DECLINED", "reason": "INSUFFICIENT_FUNDS"}, FaultType.NONE),
            ("timeout", "Payment Timeout", 504, 0, {"status": "TIMEOUT"}, FaultType.TIMEOUT),
        ],
    },
    {
        "key": "authentication",
        "name": "Authentication",
        "description": "Identity, token and session dependency.",
        "real_base_url": None,
        "scenarios": [
            ("valid-user", "Valid User", 200, 50, {"authenticated": True, "userId": "user-1001", "roles": ["customer"]}, FaultType.NONE),
            ("invalid-token", "Invalid Token", 401, 20, {"authenticated": False, "error": "INVALID_TOKEN"}, FaultType.NONE),
        ],
    },
    {
        "key": "inventory",
        "name": "Inventory",
        "description": "Availability and stock dependency.",
        "real_base_url": None,
        "scenarios": [
            ("in-stock", "In Stock", 200, 60, {"sku": "SKU-100", "available": True, "quantity": 25}, FaultType.NONE),
            ("out-of-stock", "Out of Stock", 200, 60, {"sku": "SKU-100", "available": False, "quantity": 0}, FaultType.NONE),
        ],
    },
    {
        "key": "shipping",
        "name": "Shipping",
        "description": "Shipping quote and delivery promise dependency.",
        "real_base_url": None,
        "scenarios": [
            ("standard", "Standard Delivery", 200, 90, {"method": "STANDARD", "estimatedDays": 5, "cost": 4.99}, FaultType.NONE),
            ("unavailable", "Shipping Unavailable", 503, 50, {"error": "NO_CARRIER_AVAILABLE"}, FaultType.NONE),
        ],
    },
    {
        "key": "email",
        "name": "Email",
        "description": "Transactional email provider dependency.",
        "real_base_url": None,
        "scenarios": [
            ("accepted", "Email Accepted", 202, 40, {"messageId": "msg-123", "status": "QUEUED"}, FaultType.NONE),
            ("provider-error", "Provider Error", 500, 40, {"error": "PROVIDER_FAILURE"}, FaultType.NONE),
        ],
    },
    {
        "key": "recommendation",
        "name": "Recommendation",
        "description": "Personalized recommendation dependency.",
        "real_base_url": None,
        "scenarios": [
            ("personalized", "Personalized Results", 200, 140, {"items": ["SKU-101", "SKU-207", "SKU-333"]}, FaultType.NONE),
            ("empty", "No Recommendations", 200, 80, {"items": []}, FaultType.NONE),
        ],
    },
    {
        "key": "orders",
        "name": "Orders",
        "description": "Order creation and retrieval dependency.",
        "real_base_url": None,
        "scenarios": [
            ("created", "Order Created", 201, 110, {"orderId": "ORD-90001", "status": "CREATED"}, FaultType.NONE),
            ("dependency-error", "Order Dependency Failure", 503, 70, {"error": "ORDER_SERVICE_UNAVAILABLE"}, FaultType.NONE),
        ],
    },
]


def seed_if_empty(db: Session) -> None:
    existing = db.scalar(select(ServiceDependency.id).limit(1))
    if existing is not None:
        return

    for service_data in SEED_DATA:
        service = ServiceDependency(
            key=service_data["key"],
            name=service_data["name"],
            description=service_data["description"],
            real_base_url=service_data["real_base_url"],
            mode=ServiceMode.MOCK,
        )
        db.add(service)
        db.flush()

        first_scenario = None
        for key, name, status, delay, body, fault in service_data["scenarios"]:
            scenario = Scenario(
                service_id=service.id,
                key=key,
                name=name,
                description=f"Seeded {name.lower()} behavior.",
                status_code=status,
                delay_ms=delay,
                response_body=body,
                fault_type=fault,
            )
            db.add(scenario)
            db.flush()
            first_scenario = first_scenario or scenario

        service.active_scenario_id = first_scenario.id if first_scenario else None

    db.commit()

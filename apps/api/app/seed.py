"""Seed script matching legacy/index.html seed() and SAMPLES."""

import argparse
from datetime import date, timedelta
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.core import ApiClient, Customer, Driver, Shipment, Truck, User
from app.schemas.integration import JobCreate, TrackingEventCreate
from app.services import jobs as job_svc
from app.services.outbox import dispatch_outbox_events
from app.services.rules import PORTS, compute_delay, now_iso
from app.services.security_hmac import (
    generate_credentials,
    generate_webhook_api_key,
    hash_key,
)


def _svg(color: str, cat: str) -> str:
    bodies = {
        "Container truck": (
            '<rect x="12" y="34" width="192" height="52" rx="2"/>'
            '<path d="M36 34v52M60 34v52M84 34v52M108 34v52M132 34v52M156 34v52M180 34v52" '
            'stroke-opacity=".3"/>'
        ),
        "Box truck": (
            '<rect x="12" y="32" width="142" height="54" rx="3"/>'
            '<path d="M134 40v38" stroke-opacity=".4"/>'
        ),
        "Flatbed": (
            '<rect x="12" y="76" width="196" height="10" rx="2"/>'
            '<rect x="36" y="50" width="62" height="26" rx="2"/>'
            '<rect x="106" y="56" width="62" height="20" rx="2"/>'
        ),
        "Refrigerated": (
            '<rect x="12" y="32" width="192" height="54" rx="3"/>'
            '<rect x="190" y="38" width="10" height="22" rx="2" stroke-opacity=".4"/>'
        ),
        "Tanker": (
            '<rect x="12" y="38" width="194" height="46" rx="23"/>'
            '<path d="M96 38v-6h14v6" />'
        ),
        "Van": (
            '<path d="M12 86V46q0-12 12-12h98q12 0 20 14l14 20v18z"/>'
            '<path d="M128 40h14l12 16h-26z" stroke-opacity=".5"/>'
        ),
    }
    cab = (
        ""
        if cat == "Van"
        else '<path d="M210 86V52q0-10 10-10h14q9 0 14 10l9 16v18z"/>'
        '<path d="M224 50h12l8 13h-20z" stroke-opacity=".5"/>'
    )
    wx = [44, 100, 150] if cat == "Van" else [44, 84, 236]
    wheels = "".join(
        f'<circle cx="{x}" cy="96" r="10"/><circle cx="{x}" cy="96" r="3.5" stroke-opacity=".5"/>'
        for x in wx
    )
    raw = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 120">'
        '<path d="M4 107h272" stroke="#5de68f" stroke-opacity=".2"/>'
        f'<g stroke="#5de68f" stroke-opacity=".85" stroke-width="1.4" fill="{color}" '
        f'fill-opacity=".14" stroke-linejoin="round">{bodies[cat]}{cab}{wheels}</g></svg>'
    )
    return "data:image/svg+xml;utf8," + quote(raw)


LEGACY_SHIPMENTS = [
    ("IMP-1001", "Asha Textiles", "Import", "Shanghai", "Mumbai", "JNPT", "Cotton fabric", "520811", "Container truck", -6, "Delivered", 0),
    ("IMP-1002", "Kumar Pharma", "Import", "Rotterdam", "Chennai", "Chennai", "Vaccines", "300220", "Refrigerated", -3, "Delivered", 2),
    ("EXP-2001", "Meera Exports", "Export", "Ahmedabad", "Rotterdam", "Mundra", "Granite slabs", "680221", "Flatbed", -2, "Delivered", 0),
    ("IMP-1003", "Vega Auto Parts", "Import", "Hamburg", "Mumbai", "JNPT", "Brake assemblies", "870830", "Box truck", 2, "In transit", 0),
    ("EXP-2002", "Greenleaf Foods", "Export", "Kolkata", "Dubai", "Kolkata", "Frozen vegetables", "071080", "Refrigerated", 3, "Customs", 0),
    ("IMP-1004", "Orion Steel", "Import", "Busan", "Mundra", "Mundra", "Steel coils", "721070", "Flatbed", -2, "Held", 0),
    ("IMP-1005", "Bluewave Chemicals", "Import", "Antwerp", "Mumbai", "JNPT", "Solvents", "290511", "Tanker", 5, "Ordered", 0),
    ("EXP-2003", "Asha Textiles", "Export", "Surat", "Felixstowe", "JNPT", "Garments", "620342", "Container truck", 6, "Ordered", 0),
    ("IMP-1006", "Kumar Pharma", "Import", "Basel", "Delhi", "Delhi ICD", "Lab reagents", "382200", "Refrigerated", -1, "In transit", 0),
    ("EXP-2004", "Meera Exports", "Export", "Jaipur", "Singapore", "Mundra", "Marble tiles", "680291", "Container truck", 4, "In transit", 0),
    ("IMP-1007", "Vega Auto Parts", "Import", "Nagoya", "Chennai", "Chennai", "Engine parts", "840991", "Box truck", 1, "Customs", 0),
    ("EXP-2005", "Greenleaf Foods", "Export", "Nashik", "Rotterdam", "JNPT", "Grapes", "080610", "Refrigerated", 7, "Ordered", 0),
]

LEGACY_TRUCKS = [
    ("s0", "Haul-X 40", "Container truck", "28 t", "#3d5afe", "Tata Prima", "In use", "Mumbai / JNPT", "JNPT to Pune, 12 containers", ("Ramesh Patil", "+91 98200 11001", "MH-0120230001")),
    ("s1", "CityBox 12", "Box truck", "6 t", "#5de68f", "Eicher Pro", "Available", "Mumbai / JNPT", "", None),
    ("s2", "LongBed 24", "Flatbed", "22 t", "#f26a1b", "Ashok Leyland", "In use", "Gujarat / Mundra", "Mundra to Ahmedabad, steel coils", ("Imran Khan", "+91 98200 11002", "GJ-0120220007")),
    ("s3", "ColdLine R7", "Refrigerated", "12 t", "#3d9ad1", "Mahindra Blazo", "Available", "Chennai", "", None),
    ("s4", "FluidMax 30", "Tanker", "26 t", "#d5d8dc", "BharatBenz", "Maintenance", "Delhi NCR", "Service until Friday", None),
    ("s5", "QuickVan 3", "Van", "1.5 t", "#5de68f", "Tata Ace", "In use", "Delhi NCR", "Last mile, Gurugram", ("Sunita Rao", "+91 98200 11003", "DL-0120210015")),
    ("s6", "ReeferPro 9", "Refrigerated", "9 t", "#3d9ad1", "Tata Signa", "Available", "Kolkata", "", None),
    ("s7", "BoxMax 18", "Box truck", "8 t", "#5de68f", "Eicher Pro", "Available", "Gujarat / Mundra", "", None),
]


def seed_database(db: Session) -> None:
    settings = get_settings()
    demo_users = [
        (settings.seed_admin_email, settings.seed_admin_password, "admin"),
        (settings.seed_ops_email, settings.seed_ops_password, "ops"),
        (settings.seed_viewer_email, settings.seed_viewer_password, "viewer"),
    ]
    for email, password, role in demo_users:
        clean_email = email.lower().strip()
        if not db.query(User).filter(User.email == clean_email).first():
            db.add(User(email=clean_email, password_hash=hash_password(password), role=role, active=True))

    for lid, name, cat, cap, color, make, status, region, job, drv in LEGACY_TRUCKS:
        if not db.query(Truck).filter(Truck.legacy_id == lid).first():
            truck = Truck(
                legacy_id=lid,
                name=name,
                cat=cat,
                cap=cap,
                kind="img",
                src=_svg(color, cat),
                make=make,
                status=status,
                region=region,
                job=job,
                sample=True,
                assign=None,
                log=[{"t": now_iso(), "e": "Added to fleet"}],
            )
            db.add(truck)
            db.flush()
            d_name, d_phone, d_lic = drv if drv else ("", "", "")
            db.add(Driver(truck_id=truck.id, name=d_name, phone=d_phone, license=d_lic))

    today = date.today()
    for ref, cust_name, stype, origin, dest, port, cargo, hs, ttype, eta_off, status, delay in LEGACY_SHIPMENTS:
        if not db.query(Shipment).filter(Shipment.ref == ref).first():
            cust = db.query(Customer).filter(Customer.name == cust_name).first()
            if not cust:
                cust = Customer(name=cust_name)
                db.add(cust)
                db.flush()
            eta_str = (today + timedelta(days=eta_off)).isoformat()
            actual_str = (
                (date.fromisoformat(eta_str) + timedelta(days=delay)).isoformat()
                if status == "Delivered"
                else ""
            )
            # Same generator as the API (PostgreSQL sequence) so seeded and API-created jobs never
            # collide: a fresh database seeded with hand-made refs made the first POST /jobs fail
            # with a duplicate key.
            job_ref_val = job_svc.get_next_job_ref(db)
            db.add(
                Shipment(
                    ref=ref,
                    job_ref=job_ref_val,
                    type=stype,
                    status=status,
                    cust=cust_name,
                    customer_id=cust.id,
                    origin=origin,
                    dest=dest,
                    port=port,
                    region=PORTS.get(port),
                    cargo=cargo,
                    hs=hs,
                    truck_type=ttype,
                    eta=eta_str,
                    actual=actual_str,
                    delay=compute_delay(status, actual_str, eta_str),
                    flags=[],
                    notes=[],
                    history=[{"t": now_iso(), "e": "Record created"}],
                )
            )
    db.commit()


MIN_SECRET_LENGTH = 24


def ensure_fortline_client_from_env(db: Session) -> str:
    """Create or update the "fortline" API client from environment variables.

    Needed on hosts without a shell (free tiers), where `python -m app.cli` cannot be run. All three
    FORTLINE_CLIENT_* values plus FORTLINE_WEBHOOK_URL and FORTLINE_WEBHOOK_API_KEY must be set, and
    every secret must be at least 24 characters. If none of the three FORTLINE_CLIENT_* values is set
    this does nothing. Runs at every start, so changing a variable rotates that credential.
    Returns "not configured", "created" or "updated". Never prints secret values.
    """
    s = get_settings()
    client_values = {
        "FORTLINE_CLIENT_API_KEY": s.fortline_client_api_key,
        "FORTLINE_CLIENT_INBOUND_SECRET": s.fortline_client_inbound_secret,
        "FORTLINE_CLIENT_WEBHOOK_SECRET": s.fortline_client_webhook_secret,
    }
    if not any(client_values.values()):
        return "not configured"
    required = {
        **client_values,
        "FORTLINE_WEBHOOK_URL": s.fortline_webhook_url,
        "FORTLINE_WEBHOOK_API_KEY": s.fortline_webhook_api_key,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise ValueError(f"Incomplete Fortline client configuration, missing: {', '.join(missing)}")
    too_short = [
        name
        for name, value in required.items()
        if name != "FORTLINE_WEBHOOK_URL" and len(value) < MIN_SECRET_LENGTH
    ]
    if too_short:
        raise ValueError(f"These values must be at least {MIN_SECRET_LENGTH} characters: {', '.join(too_short)}")

    client = db.scalar(select(ApiClient).where(ApiClient.name == "fortline"))
    action = "updated"
    if client is None:
        client = ApiClient(name="fortline", scopes=["jobs:read", "jobs:write", "events:write"], active=True)
        db.add(client)
        action = "created"
    client.api_key_hash = hash_key(s.fortline_client_api_key)
    client.inbound_secret = s.fortline_client_inbound_secret
    client.webhook_secret = s.fortline_client_webhook_secret
    client.webhook_url = s.fortline_webhook_url
    client.webhook_api_key = s.fortline_webhook_api_key
    client.active = True
    db.commit()
    return action


def seed_sahyadri_jobs(db: Session) -> tuple[str, str, str]:
    seed_database(db)

    # Create the fortline client if missing. The webhook URL and the key Portline presents to
    # Fortline come from the environment (FORTLINE_WEBHOOK_URL / FORTLINE_WEBHOOK_API_KEY) so they
    # match Fortline's configuration; otherwise a key is generated and printed once.
    settings = get_settings()
    webhook_url = (
        settings.fortline_webhook_url
        or "http://host.docker.internal:8002/api/integrations/portline/events"
    )
    existing_client = db.scalar(select(ApiClient).where(ApiClient.name == "fortline"))
    if not existing_client:
        api_key, in_sec, wh_sec = generate_credentials()
        client = ApiClient(
            name="fortline",
            api_key_hash=hash_key(api_key),
            inbound_secret=in_sec,
            webhook_url=webhook_url,
            webhook_secret=wh_sec,
            webhook_api_key=settings.fortline_webhook_api_key or generate_webhook_api_key(),
            scopes=["jobs:read", "jobs:write", "events:write"],
            active=True,
        )
        db.add(client)
        db.commit()
    else:
        api_key, in_sec, wh_sec = (
            "(already seeded)",
            existing_client.inbound_secret,
            existing_client.webhook_secret,
        )
        # Upgrade path: set the key/URL from the environment on an existing client.
        if settings.fortline_webhook_api_key:
            existing_client.webhook_api_key = settings.fortline_webhook_api_key
        if settings.fortline_webhook_url:
            existing_client.webhook_url = settings.fortline_webhook_url
        db.commit()

    # Create 3 active road jobs through the service layer
    sample_jobs = [
        JobCreate(
            customer_name="Sahyadri Exports Pvt Ltd",
            type="Export",
            origin="Navi Mumbai Warehouse",
            destination="JNPT Terminal 4",
            port="JNPT",
            cargo="Automotive forgings",
            hs="870829",
            container_no="CSQU3054383",
            truck_type="Container truck",
            eta=(date.today() + timedelta(days=2)).isoformat(),
        ),
        JobCreate(
            customer_name="Sahyadri Exports Pvt Ltd",
            type="Import",
            origin="JNPT Gateway Terminal",
            destination="Pune Chakan Plant",
            port="JNPT",
            cargo="Precision machine tools",
            hs="845811",
            container_no="MSKU9023419",
            truck_type="Flatbed",
            eta=(date.today() + timedelta(days=1)).isoformat(),
        ),
        JobCreate(
            customer_name="Sahyadri Exports Pvt Ltd",
            type="Export",
            origin="Nashik Cold Storage",
            destination="Mundra CFS",
            port="Mundra",
            cargo="Fresh seedless grapes",
            hs="080610",
            container_no="TCLU4412093",
            truck_type="Refrigerated",
            eta=(date.today() + timedelta(days=3)).isoformat(),
        ),
    ]

    for jc in sample_jobs:
        # Check if already seeded
        already = db.scalar(select(Shipment).where(Shipment.cargo == jc.cargo))
        if already:
            continue
        job = job_svc.create_job(db, jc)
        # Assign truck if available
        avail = job_svc.list_available_trucks(db, truck_class=jc.truck_type)
        if avail:
            job_svc.assign_truck_to_job(db, job.job_ref, avail[0].id)
            # Record departed event
            job_svc.record_tracking_event(
                db,
                job.job_ref,
                TrackingEventCreate(
                    type="truck.departed_pickup",
                    source="driver",
                    payload={"location": {"lat": 18.95, "lng": 72.95}},
                ),
            )

    dispatch_outbox_events(db)
    return api_key, in_sec, wh_sec


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="legacy")
    args = parser.parse_args()

    db = get_session_factory()()
    try:
        if args.scenario == "sahyadri-jobs":
            k, in_s, wh_s = seed_sahyadri_jobs(db)
            print("\n=======================================================")
            print("PORTLINE: SEEDED SAHYADRI-JOBS & FORTLINE CLIENT")
            print(f"API_KEY:        {k}")
            print(f"INBOUND_SECRET: {in_s}")
            print(f"WEBHOOK_SECRET: {wh_s}")
            client = db.scalar(select(ApiClient).where(ApiClient.name == "fortline"))
            if client and client.webhook_api_key:
                print("WEBHOOK_API_KEY (set this as PORTLINE_INBOUND_API_KEY in Fortline):")
                print(f"                {client.webhook_api_key}")
            print("=======================================================\n")
        else:
            seed_database(db)
            print("Seeded users, 8 trucks, and 12 shipments.")
            print(f"Fortline API client from environment: {ensure_fortline_client_from_env(db)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()

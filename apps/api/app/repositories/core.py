import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.core import AuditLog, Document, Driver, Maintenance, Shipment, Truck, User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email.lower().strip()))

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def list_all(self) -> list[User]:
        return list(self.db.scalars(select(User).order_by(User.created_at.asc())))

    def create(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user


class ShipmentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_all(self) -> list[Shipment]:
        return list(
            self.db.scalars(
                select(Shipment)
                .options(
                    selectinload(Shipment.documents),
                    selectinload(Shipment.truck).selectinload(Truck.driver),
                )
                .order_by(Shipment.created_at.desc())
            )
        )

    def get_by_ref(self, ref: str) -> Shipment | None:
        return self.db.scalar(
            select(Shipment)
            .where(Shipment.ref == ref)
            .options(
                selectinload(Shipment.documents),
                selectinload(Shipment.truck).selectinload(Truck.driver),
            )
        )

    def create(self, shipment: Shipment) -> Shipment:
        self.db.add(shipment)
        self.db.flush()
        return shipment

    def delete(self, shipment: Shipment) -> None:
        self.db.delete(shipment)
        self.db.flush()


class TruckRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_all(self) -> list[Truck]:
        return list(
            self.db.scalars(
                select(Truck)
                .options(selectinload(Truck.driver), selectinload(Truck.maint_records))
                .order_by(Truck.created_at.asc())
            )
        )

    def get_by_any_id(self, truck_id: str) -> Truck | None:
        stmt = (
            select(Truck)
            .options(selectinload(Truck.driver), selectinload(Truck.maint_records))
        )
        try:
            parsed = uuid.UUID(truck_id)
            truck = self.db.scalar(stmt.where(Truck.id == parsed))
            if truck:
                return truck
        except ValueError:
            pass
        return self.db.scalar(stmt.where(Truck.legacy_id == truck_id))

    def create(self, truck: Truck) -> Truck:
        self.db.add(truck)
        self.db.flush()
        return truck

    def delete(self, truck: Truck) -> None:
        self.db.delete(truck)
        self.db.flush()

    def get_or_create_driver(self, truck: Truck) -> Driver:
        if truck.driver is not None:
            return truck.driver
        drv = Driver(truck_id=truck.id, name="", phone="", license="")
        self.db.add(drv)
        self.db.flush()
        truck.driver = drv
        return drv

    def add_maintenance(self, maint: Maintenance) -> Maintenance:
        self.db.add(maint)
        self.db.flush()
        return maint

    def get_maintenance(self, truck_id: uuid.UUID, maint_id: str) -> Maintenance | None:
        try:
            mid = uuid.UUID(maint_id)
        except ValueError:
            return None
        return self.db.scalar(
            select(Maintenance).where(Maintenance.id == mid, Maintenance.truck_id == truck_id)
        )


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_by_ref(self, ref: str, include_deleted: bool = False) -> list[Document]:
        q = select(Document).where(Document.ref == ref)
        if not include_deleted:
            q = q.where(Document.deleted_at.is_(None))
        return list(self.db.scalars(q.order_by(Document.added.desc())))

    def get_by_id(self, doc_id: str) -> Document | None:
        try:
            parsed = uuid.UUID(doc_id)
        except ValueError:
            return None
        return self.db.get(Document, parsed)

    def create(self, doc: Document) -> Document:
        self.db.add(doc)
        self.db.flush()
        return doc

    def delete(self, doc: Document) -> None:
        self.db.delete(doc)
        self.db.flush()


class AuditRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def record(
        self,
        actor_id: uuid.UUID | None,
        actor_email: str,
        action: str,
        entity: str,
        entity_id: str,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
    ) -> AuditLog:
        entry = AuditLog(
            actor_id=actor_id,
            actor_email=actor_email,
            action=action,
            entity=entity,
            entity_id=entity_id,
            before=before,
            after=after,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

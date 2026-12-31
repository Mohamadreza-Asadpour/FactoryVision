"""Product management endpoints (types with quality requirements + products)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user, require_capability
from backend.app.database.session import get_db
from backend.app.models.entities import Product, ProductType, User
from backend.app.schemas.api import ProductIn, ProductTypeIn, ProductTypeOut

router = APIRouter(prefix="/products", tags=["products"])


def _type_to_dict(row: ProductType) -> dict[str, Any]:
    return ProductTypeOut.model_validate(row).model_dump()


@router.get("/types")
def list_product_types(db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)) -> list[dict]:
    return [_type_to_dict(r) for r in db.query(ProductType).all()]


@router.post("/types", status_code=status.HTTP_201_CREATED)
def create_product_type(body: ProductTypeIn, db: Session = Depends(get_db),
                        user: User = Depends(require_capability("manage_products"))
                        ) -> dict:
    if db.query(ProductType).filter_by(code=body.code).one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"product type '{body.code}' already exists")
    row = ProductType(**body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return _type_to_dict(row)


@router.put("/types/{code}")
def update_product_type(code: str, body: ProductTypeIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(require_capability("manage_products"))
                        ) -> dict:
    row = db.query(ProductType).filter_by(code=code).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "product type not found")
    data = body.model_dump()
    data["code"] = code  # code is immutable identity
    for key, value in data.items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return _type_to_dict(row)


@router.delete("/types/{code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product_type(code: str, db: Session = Depends(get_db),
                        user: User = Depends(require_capability("manage_products"))
                        ) -> None:
    row = db.query(ProductType).filter_by(code=code).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "product type not found")
    db.delete(row)
    db.commit()


@router.get("")
def list_products(page: int = 1, page_size: int = 50,
                  db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)) -> dict[str, Any]:
    from backend.app.schemas.api import Page
    query = db.query(Product)
    total = query.count()
    rows = (query.order_by(Product.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    items = []
    for r in rows:
        items.append({
            "id": r.id, "serial_number": r.serial_number,
            "batch_number": r.batch_number,
            "product_type_code": r.product_type.code if r.product_type else "",
            "created_at": r.created_at.isoformat(),
        })
    return Page(items=items, total=total, page=page, page_size=page_size,
                pages=max(1, (total + page_size - 1) // page_size)).model_dump()


@router.post("", status_code=status.HTTP_201_CREATED)
def create_product(body: ProductIn, db: Session = Depends(get_db),
                   user: User = Depends(require_capability("manage_products"))
                   ) -> dict[str, Any]:
    if db.query(Product).filter_by(serial_number=body.serial_number).one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"product '{body.serial_number}' already exists")
    pt = db.query(ProductType).filter_by(code=body.product_type_code).one_or_none()
    if pt is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"product type '{body.product_type_code}' not found")
    row = Product(serial_number=body.serial_number,
                  batch_number=body.batch_number, product_type_id=pt.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "serial_number": row.serial_number,
            "batch_number": row.batch_number,
            "product_type_code": pt.code,
            "created_at": row.created_at.isoformat()}


from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.catalog.models import Product, ProductVariant
from app.catalog.service import CatalogService
from app.database.base import Base


@pytest.fixture
def db_session():
    """Create an isolated SQLite database for service tests."""

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def service(db_session):
    """Provide a catalog service using the test database."""

    return CatalogService(db_session)


@pytest.fixture
def sample_product(db_session):
    """Create a sample product with one variant."""

    product = Product(
        name="Floral Summer Dress",
        slug="floral-summer-dress",
        brand="Zoey Bambini",
        variants=[
            ProductVariant(
                sku="ZB-DRESS-PINK-4",
                size="4 years",
                colour="Pink",
                price=Decimal("25000.00"),
                stock_quantity=12,
            )
        ],
    )

    db_session.add(product)
    db_session.commit()

    return product


def test_create_product_commits_transaction(service, db_session):
    product = Product(
        name="Cotton T-Shirt",
        slug="cotton-t-shirt",
        brand="Zoey Bambini",
    )

    created = service.create_product(product)

    assert created.id is not None

    saved = db_session.get(Product, created.id)

    assert saved is not None
    assert saved.name == "Cotton T-Shirt"


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("", "valid-slug"),
        ("   ", "valid-slug"),
        ("Valid Product", ""),
        ("Valid Product", "   "),
    ],
)
def test_create_product_rejects_invalid_input(service, name, slug):
    product = Product(name=name, slug=slug)

    with pytest.raises(ValueError):
        service.create_product(product)


def test_create_product_rolls_back_on_database_error(
    service,
    db_session,
):
    existing = Product(
        name="Existing Product",
        slug="existing-product",
    )

    db_session.add(existing)
    db_session.commit()

    duplicate = Product(
        name="Duplicate Product",
        slug="existing-product",
    )

    with pytest.raises(IntegrityError):
        service.create_product(duplicate)

    saved_products = db_session.scalars(
        select(Product)
    ).all()

    assert len(saved_products) == 1
    assert saved_products[0].name == "Existing Product"


def test_get_product(service, sample_product):
    product = service.get_product(sample_product.id)

    assert product is not None
    assert product.name == "Floral Summer Dress"


def test_get_product_rejects_invalid_id(service):
    with pytest.raises(ValueError):
        service.get_product(0)


def test_get_product_by_slug(service, sample_product):
    product = service.get_product_by_slug(
        "  floral-summer-dress  "
    )

    assert product is not None
    assert product.slug == "floral-summer-dress"


def test_get_product_by_slug_rejects_empty_slug(service):
    with pytest.raises(ValueError):
        service.get_product_by_slug("   ")


def test_get_variant_by_sku(service, sample_product):
    variant = service.get_variant_by_sku(
        "  ZB-DRESS-PINK-4  "
    )

    assert variant is not None
    assert variant.sku == "ZB-DRESS-PINK-4"


def test_get_variant_by_sku_rejects_empty_sku(service):
    with pytest.raises(ValueError):
        service.get_variant_by_sku("   ")


def test_list_products(service, sample_product):
    products = service.list_products(
        offset=0,
        limit=20,
    )

    assert len(products) == 1
    assert products[0].name == "Floral Summer Dress"


@pytest.mark.parametrize(
    ("offset", "limit"),
    [
        (-1, 20),
        (0, 0),
        (0, 101),
    ],
)
def test_list_products_rejects_invalid_pagination(
    service,
    offset,
    limit,
):
    with pytest.raises(ValueError):
        service.list_products(
            offset=offset,
            limit=limit,
        )


def test_update_product_commits_transaction(
    service,
    sample_product,
    db_session,
):
    updated = service.update_product(
        sample_product.id,
        {"name": "Updated Summer Dress"},
    )

    assert updated is not None
    assert updated.name == "Updated Summer Dress"

    db_session.expire_all()

    saved = db_session.get(Product, sample_product.id)

    assert saved.name == "Updated Summer Dress"


def test_update_product_not_found(service):
    updated = service.update_product(
        99999,
        {"name": "Missing Product"},
    )

    assert updated is None


def test_delete_product_commits_transaction(
    service,
    sample_product,
    db_session,
):
    product_id = sample_product.id

    deleted = service.delete_product(product_id)

    assert deleted is True
    assert db_session.get(Product, product_id) is None


def test_delete_product_not_found(service):
    deleted = service.delete_product(99999)

    assert deleted is False

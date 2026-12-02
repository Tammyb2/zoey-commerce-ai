
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.catalog.models import (
    Product,
    ProductCategory,
    ProductImage,
    ProductVariant,
)
from app.catalog.repository import CatalogRepository
from app.database.base import Base


@pytest.fixture
def db_session():
    """Create an isolated temporary SQLite database for each test."""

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
def repository(db_session):
    """Provide a repository using the isolated test session."""

    return CatalogRepository(db_session)


@pytest.fixture
def sample_product(db_session):
    """Create a product with a category, variant and image."""

    category = ProductCategory(
        name="Girls Dresses",
        slug="girls-dresses",
    )

    product = Product(
        name="Floral Summer Dress",
        slug="floral-summer-dress",
        brand="Zoey Bambini",
        description="A colourful summer dress.",
        categories=[category],
        variants=[
            ProductVariant(
                sku="ZB-DRESS-PINK-4",
                size="4 years",
                colour="Pink",
                price=Decimal("25000.00"),
                stock_quantity=12,
            )
        ],
        images=[
            ProductImage(
                image_url="https://example.com/dress.jpg",
                alt_text="Pink floral summer dress",
                is_primary=True,
            )
        ],
    )

    db_session.add(product)
    db_session.commit()

    return product


def test_create_product(repository, db_session):
    product = Product(
        name="Cotton T-Shirt",
        slug="cotton-t-shirt",
        brand="Zoey Bambini",
    )

    created = repository.create_product(product)
    db_session.commit()

    assert created.id is not None
    assert created.name == "Cotton T-Shirt"


def test_get_product_by_id(repository, sample_product):
    product = repository.get_product_by_id(sample_product.id)

    assert product is not None
    assert product.name == "Floral Summer Dress"
    assert len(product.variants) == 1
    assert len(product.categories) == 1
    assert len(product.images) == 1


def test_get_product_by_slug(repository, sample_product):
    product = repository.get_product_by_slug(
        "floral-summer-dress"
    )

    assert product is not None
    assert product.id == sample_product.id
    assert product.brand == "Zoey Bambini"


def test_get_variant_by_sku(repository, sample_product):
    variant = repository.get_variant_by_sku(
        "ZB-DRESS-PINK-4"
    )

    assert variant is not None
    assert variant.size == "4 years"
    assert variant.colour == "Pink"
    assert variant.price == Decimal("25000.00")
    assert variant.product.name == "Floral Summer Dress"


def test_list_products_with_pagination(
    repository,
    db_session,
    sample_product,
):
    second_product = Product(
        name="Cotton T-Shirt",
        slug="cotton-t-shirt",
        is_active=True,
    )

    inactive_product = Product(
        name="Old Collection Dress",
        slug="old-collection-dress",
        is_active=False,
    )

    db_session.add_all([second_product, inactive_product])
    db_session.commit()

    products = repository.list_products(
        offset=0,
        limit=1,
    )

    assert len(products) == 1

    all_active = repository.list_products(
        offset=0,
        limit=10,
    )

    assert len(all_active) == 2
    assert all(product.is_active for product in all_active)

    all_products = repository.list_products(
        offset=0,
        limit=10,
        active_only=False,
    )

    assert len(all_products) == 3


def test_update_product(repository, sample_product, db_session):
    updated = repository.update_product(
        sample_product.id,
        {
            "name": "Updated Floral Summer Dress",
            "brand": "Zoey Bambini",
        },
    )

    db_session.commit()

    assert updated is not None
    assert updated.name == "Updated Floral Summer Dress"


def test_update_product_not_found(repository):
    updated = repository.update_product(
        99999,
        {"name": "Nonexistent Product"},
    )

    assert updated is None


def test_update_product_rejects_unsupported_fields(repository):
    with pytest.raises(ValueError):
        repository.update_product(
            1,
            {"price": Decimal("1000.00")},
        )


def test_update_product_rejects_empty_updates(repository):
    with pytest.raises(ValueError):
        repository.update_product(1, {})


def test_delete_product(repository, sample_product, db_session):
    product_id = sample_product.id

    deleted = repository.delete_product(product_id)
    db_session.commit()

    assert deleted is True

    remaining = db_session.scalar(
        select(Product).where(Product.id == product_id)
    )

    assert remaining is None


def test_delete_product_not_found(repository):
    deleted = repository.delete_product(99999)

    assert deleted is False

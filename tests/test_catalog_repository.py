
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


@pytest.fixture
def search_catalog(db_session):
    """Create several products and variants for search tests."""

    dresses_category = ProductCategory(
        name="Girls Dresses",
        slug="girls-dresses",
    )

    tops_category = ProductCategory(
        name="Girls Tops",
        slug="girls-tops",
    )

    shorts_category = ProductCategory(
        name="Boys Shorts",
        slug="boys-shorts",
    )

    floral_dress = Product(
        name="Floral Summer Dress",
        slug="floral-summer-dress",
        brand="Zoey Bambini",
        description="A colourful summer dress with floral print.",
        categories=[dresses_category],
        variants=[
            ProductVariant(
                sku="ZB-DRESS-PINK-4",
                size="4 years",
                colour="Pink",
                price=Decimal("25000.00"),
                stock_quantity=12,
            ),
            ProductVariant(
                sku="ZB-DRESS-BLUE-6",
                size="6 years",
                colour="Blue",
                price=Decimal("30000.00"),
                stock_quantity=5,
            ),
        ],
    )

    cotton_tshirt = Product(
        name="Cotton T-Shirt",
        slug="cotton-t-shirt",
        brand="Zoey Bambini",
        description="A soft cotton everyday t-shirt.",
        categories=[tops_category],
        variants=[
            ProductVariant(
                sku="ZB-TSHIRT-WHITE-4",
                size="4 years",
                colour="White",
                price=Decimal("12000.00"),
                stock_quantity=20,
            ),
        ],
    )

    denim_shorts = Product(
        name="Denim Shorts",
        slug="denim-shorts",
        brand="Zoey Bambini",
        description="Comfortable blue denim shorts.",
        categories=[shorts_category],
        variants=[
            ProductVariant(
                sku="ZB-SHORTS-BLUE-6",
                size="6 years",
                colour="Blue",
                price=Decimal("18000.00"),
                stock_quantity=0,
            ),
        ],
    )

    products = [
        floral_dress,
        cotton_tshirt,
        denim_shorts,
    ]

    db_session.add_all(products)
    db_session.commit()

    return {
        "floral_dress": floral_dress,
        "cotton_tshirt": cotton_tshirt,
        "denim_shorts": denim_shorts,
    }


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


def test_search_products_by_keyword(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword="floral",
        category=None,
        size=None,
        colour=None,
    )

    assert len(products) == 1
    assert products[0].name == "Floral Summer Dress"


def test_search_products_by_category(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category="Girls Dresses",
        size=None,
        colour=None,
    )

    assert len(products) == 1
    assert products[0].name == "Floral Summer Dress"



def test_search_products_by_size(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category=None,
        size="4 years",
        colour=None,
    )

    assert len(products) == 2
    assert all(
        variant.size == "4 years"
        for product in products
        for variant in product.variants
    )


def test_search_products_by_colour(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour="pink",
    )

    assert len(products) == 1
    assert products[0].name == "Floral Summer Dress"
    assert products[0].variants[0].colour == "Pink"


def test_search_products_by_minimum_price(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour=None,
        min_price=Decimal("20000.00"),
    )

    assert len(products) == 1
    assert products[0].name == "Floral Summer Dress"


def test_search_products_by_maximum_price(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour=None,
        max_price=Decimal("20000.00"),
        in_stock_only=False
    )

    assert len(products) == 2
    assert all(
        variant.price <= Decimal("20000.00")
        for product in products
        for variant in product.variants
    )


def test_search_products_excludes_out_of_stock_variants_by_default(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour=None,
    )

    product_names = [product.name for product in products]

    assert "Denim Shorts" not in product_names

    for product in products:
        assert all(
            variant.stock_quantity > 0
            for variant in product.variants
        )


def test_search_products_includes_out_of_stock_variants_when_requested(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour=None,
        in_stock_only=False,
    )

    product_names = [product.name for product in products]

    assert "Denim Shorts" in product_names

def test_search_products_requires_all_variant_filters_to_match_same_variant(
    repository,
    search_catalog,
):
    products = repository.search_products(
        keyword=None,
        category=None,
        size="6 years",
        colour="pink",
    )

    assert len(products) == 0

def test_search_products_excludes_inactive_products(
    repository,
    db_session,
    search_catalog,
):
    inactive_product = Product(
        name="Inactive Party Dress",
        slug="inactive-party-dress",
        is_active=False,
        variants=[
            ProductVariant(
                sku="ZB-INACTIVE-001",
                size="4 years",
                colour="Pink",
                price=Decimal("20000.00"),
                stock_quantity=10,
            )
        ],
    )

    db_session.add(inactive_product)
    db_session.commit()

    products = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour=None,
    )

    product_names = [product.name for product in products]

    assert "Inactive Party Dress" not in product_names


def test_search_products_excludes_inactive_variants(
    repository,
    db_session,
    search_catalog,
):
    floral_dress = search_catalog["floral_dress"]

    floral_dress.variants[0].is_active = False
    db_session.commit()

    products = repository.search_products(
        keyword="floral",
        category=None,
        size=None,
        colour=None,
    )

    assert len(products) == 1

    assert all(
        variant.is_active
        for product in products
        for variant in product.variants
    )

    assert all(
        variant.sku != "ZB-DRESS-PINK-4"
        for product in products
        for variant in product.variants
    )

def test_search_products_supports_pagination(
    repository,
    search_catalog,
):
    first_page = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour=None,
        offset=0,
        limit=1,
    )

    second_page = repository.search_products(
        keyword=None,
        category=None,
        size=None,
        colour=None,
        offset=1,
        limit=1,
    )

    assert len(first_page) == 1
    assert len(second_page) == 1
    assert first_page[0].id != second_page[0].id
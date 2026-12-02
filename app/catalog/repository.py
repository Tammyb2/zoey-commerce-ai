from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.catalog.models import Product, ProductVariant


class CatalogRepository:
    """
    Handles database operations for the Zoey product catalog.

    This class does not commit transactions.
    Transaction management is handled by the catalog service layer
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_product(self, product: Product) -> Product:
        """
        Add a product and its related records to the session.
        """

        self.db.add(product)
        self.db.flush()

        return product

    def get_product_by_id(self, product_id: int) -> Product | None:
        """Retrieve a product by ID, including its relationships."""

        statement = (select(Product).options(selectinload(Product.variants),
                                             selectinload(Product.categories),
                                             selectinload(Product.images),
                                             selectinload(Product.source_mappings)).where(
                                                 Product.id == product_id))

        return self.db.scalar(statement)

    def get_product_by_slug(self, slug: str) -> Product | None:
        """Retrieve a product using its unique slug."""

        statement = (select(Product).options(selectinload(Product.variants),
                                             selectinload(Product.categories),
                                             selectinload(Product.images),
                                             selectinload(Product.source_mappings)).where(
                                                 Product.slug == slug))

        return self.db.scalar(statement)

    def get_variant_by_sku(
        self,
        sku: str,
    ) -> ProductVariant | None:
        """Retrieve a product variant using its unique SKU."""

        statement = (
            select(ProductVariant)
            .options(selectinload(ProductVariant.product))
            .where(ProductVariant.sku == sku)
        )

        return self.db.scalar(statement)

    def list_products(
        self,
        offset: int = 0,
        limit: int = 20,
        active_only: bool = True,
    ) -> list[Product]:
        """Retrieve products with pagination."""

        statement = (
            select(Product)
            .options(
                selectinload(Product.variants),
                selectinload(Product.categories),
                selectinload(Product.images),
            )
            .order_by(Product.id)
            .offset(offset)
            .limit(limit)
        )

        if active_only:
            statement = statement.where(Product.is_active.is_(True))

        return list(self.db.scalars(statement).all())

    def update_product(
        self,
        product_id: int,
        updates: dict[str, object],
    ) -> Product | None:
        """
        Update permitted product fields.

        Returns None when the product does not exist.
        """

        allowed_fields = {
            "name",
            "slug",
            "description",
            "brand",
            "is_active",
        }

        if not updates:
            raise ValueError("At least one update field is required.")

        invalid_fields = set(updates) - allowed_fields

        if invalid_fields:
            raise ValueError(
                f"Unsupported product fields: {sorted(invalid_fields)}"
            )

        product = self.get_product_by_id(product_id)

        if product is None:
            return None

        for field, value in updates.items():
            setattr(product, field, value)

        self.db.flush()

        return product

    def delete_product(self, product_id: int) -> bool:
        """Delete a product by ID."""

        product = self.get_product_by_id(product_id)

        if product is None:
            return False

        self.db.delete(product)
        self.db.flush()

        return True

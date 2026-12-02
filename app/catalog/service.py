from app.catalog.models import Product, ProductVariant
from app.catalog.repository import CatalogRepository
from sqlalchemy.orm import Session


class CatalogService:
    """
    Implements business operations for the zoey product catalog.

    This service manages database transactions and delegates
    database queries to CatalogRepository.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = CatalogRepository(db)

    def create_product(self, product: Product) -> Product:
        """
        Create a product and commit the transaction.
        """

        try:
            if not product.name or not product.name.strip():
                raise ValueError("Product name is required.")

            if not product.slug or not product.slug.strip():
                raise ValueError("Product slug is required")

            created_product = self.repository.create_product(product)

            self.db.commit()
            self.db.refresh(created_product)

            return created_product

        except Exception:
            self.db.rollback()
            raise

    def get_product(self, product_id: int) -> Product | None:
        """Retrieve a product by its database ID."""

        if product_id <= 0:
            raise ValueError("Product ID must be greater than zero.")

        return self.repository.get_product_by_id(product_id)

    def get_product_by_slug(self, slug: str) -> Product | None:
        """Retrieve a product using its slug"""

        if not slug or not slug.strip():
            raise ValueError("Product slug is required")

        return self.repository.get_product_by_slug(slug.strip())

    def get_variant_by_sku(self, sku: str) -> ProductVariant | None:
        """Retrieve a product variant using its SKU."""

        if not sku or not sku.strip():
            raise ValueError("Product SKU is required.")

        return self.repository.get_variant_by_sku(sku.strip())

    def list_products(
        self,
        offset: int = 0,
        limit: int = 20,
        active_only: bool = True,
    ) -> list[Product]:
        """List products with pagination."""

        if offset < 0:
            raise ValueError("Offset cannot be negative.")

        if limit < 1 or limit > 100:
            raise ValueError("Limit must be between 1 and 100.")

        return self.repository.list_products(
            offset=offset,
            limit=limit,
            active_only=active_only,
        )

    def update_product(
        self,
        product_id: int,
        updates: dict[str, object],
    ) -> Product | None:
        """Update a product and commit the transaction."""

        try:
            if product_id <= 0:
                raise ValueError("Product ID must be greater than zero.")

            updated_product = self.repository.update_product(
                product_id,
                updates,
            )

            if updated_product is None:
                self.db.rollback()
                return None

            self.db.commit()
            self.db.refresh(updated_product)

            return updated_product

        except Exception:
            self.db.rollback()
            raise

    def delete_product(self, product_id: int) -> bool:
        """Delete a product and commit the transaction."""

        try:
            if product_id <= 0:
                raise ValueError("Product ID must be greater than zero.")

            deleted = self.repository.delete_product(product_id)

            if deleted:
                self.db.commit()
            else:
                self.db.rollback()

            return deleted

        except Exception:
            self.db.rollback()
            raise

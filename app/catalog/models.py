from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (Boolean,
                        CheckConstraint,
                        Column,
                        DateTime,
                        ForeignKey,
                        Integer,
                        Numeric,
                        String,
                        Table,
                        Text,
                        UniqueConstraint,
                        func)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


# Many to many relationships between products and categories.
product_category_association = Table("product_category_association",
                                     Base.metadata,
                                     Column("product_id",
                                            ForeignKey("products.id", ondelete="CASCADE"),
                                            primary_key=True),
                                            Column("category_id",
                                                   ForeignKey("product_categories.id", ondelete="CASCADE"),
                                                   primary_key=True))




class Product(Base):
    """Represents a product sold by Zoey Bambini."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer,
                                    primary_key=True,
                                    index=True)

    name: Mapped[str] = mapped_column(String(255),
                                      nullable=False)

    slug: Mapped[str] = mapped_column(String(255),
                                      unique=True,
                                      nullable=False,
                                      index=True)

    description: Mapped[str | None] = mapped_column(Text,
                                                    nullable=True)

    brand: Mapped[str | None] = mapped_column(String(100),
                                              nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean,
                                            default=True,
                                            nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now(),
                                                 nullable=False)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False)

    variants: Mapped[list[ProductVariant]] = relationship(back_populates="product",
                                                          cascade="all, delete-orphan")

    categories: Mapped[list[ProductCategory]] = relationship(
        secondary=product_category_association,
        back_populates="products")

    images: Mapped[list[ProductImage]] = relationship(back_populates="product",
                                                      cascade="all, delete-orphan")

    source_mappings: Mapped[list[ProductSourceMapping]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Product(id={self.id}, name={self.name!r})>"

class ProductVariant(Base):
    """Represents a specific purchasable version of a product"""

    __tablename__ = "product_variants"

    __table_args__ = (CheckConstraint("price >= 0",
                                      name="ck_product_variants_price_nonnegative"),
                                      CheckConstraint("stock_quantity>=0",
                                                      name="ck_product_variants_stock_nonnegative"))

    id: Mapped[int] = mapped_column(Integer,
                                    primary_key=True,
                                    index=True)

    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"),
                                            nullable=False,
                                            index=True)

    sku: Mapped[str] = mapped_column(String(100),
                                     unique=True,
                                     nullable=False,
                                     index=True)

    size: Mapped[str | None] = mapped_column(String(50),
                                             nullable=True)

    colour: Mapped[str | None] = mapped_column(String(50),
                                               nullable=True)

    price: Mapped[Decimal] = mapped_column(Numeric(12,2),
                                           nullable=False)

    stock_quantity: Mapped[int] = mapped_column(Integer,
                                                default=0,
                                                nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean,
                                            default=True,
                                            nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 server_default=func.now(),
                                                 nullable=False)

    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                server_default=func.now(),
                                                onupdate=func.now(),
                                                nullable=False)

    product: Mapped[Product] = relationship(back_populates="variants")

    source_mappings: Mapped[list[ProductSourceMapping]] = relationship(
        back_populates="variant",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<ProductVariant(id={self.id}, sku={self.sku!r})>"



class ProductCategory(Base):
    """Represents a category used to organize products."""

    __tablename__ = "product_categories"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    slug: Mapped[str] = mapped_column(
        String(120),
        unique=True,
        nullable=False,
        index=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    products: Mapped[list[Product]] = relationship(
        secondary=product_category_association,
        back_populates="categories",
    )

    def __repr__(self) -> str:
        return f"<ProductCategory(id={self.id}, name={self.name!r})>"


class ProductImage(Base):
    """Stores images associated with a product."""

    __tablename__ = "product_images"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    image_url: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )

    alt_text: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    product: Mapped[Product] = relationship(
        back_populates="images",
    )

    def __repr__(self) -> str:
        return f"<ProductImage(id={self.id}, product_id={self.product_id})>"


class ProductSourceMapping(Base):
    """Maps Zoey catalog records to external commerce platform records."""

    __tablename__ = "product_source_mappings"

    __table_args__ = (
        UniqueConstraint(
            "source",
            "external_id",
            name="uq_product_source_external_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    variant_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    source: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    external_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    product: Mapped[Product] = relationship(
        back_populates="source_mappings",
    )

    variant: Mapped[ProductVariant | None] = relationship(
        back_populates="source_mappings",
    )

    def __repr__(self) -> str:
        return (
            f"<ProductSourceMapping("
            f"source={self.source!r}, external_id={self.external_id!r})>"
        )

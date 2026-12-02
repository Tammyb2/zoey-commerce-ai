from sqlalchemy.orm import DeclarativeBase

class Base(DeclarativeBase):
    """
    Shared declarative base for all Zoey database models.

    Product models, variants, categories and other database entities
    will inherit from this class.
    """

    pass

from sqlalchemy import Column, BigInteger, String, Text, DateTime, func

from app.db.session import Base


class Article(Base):
    __tablename__ = "articles"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    title = Column(String(512), nullable=False)

    # URL Google News / source (longue) => TEXT
    original_url = Column(Text, nullable=False)

    # Dédoublonnage stable (indexable) => sha256(url)
    url_hash = Column(String(64), nullable=False, unique=True, index=True)

    # slug local
    slug = Column(String(255), nullable=False, unique=True, index=True)

    source = Column(String(255), nullable=True)
    published_at = Column(DateTime, nullable=True)

    excerpt = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)

    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Depends, Query, Response, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import text, func
from sqlalchemy.orm import Session
from sqlalchemy.dialects.mysql import insert as mysql_insert

from app.core.config import settings
from app.db.session import Base, engine, get_db, SessionLocal
from app.models.article import Article
from app.services.rss_service import fetch_and_parse_rss
from app.services.slug_service import slugify


def _build_slug(title: str, url_hash: str) -> str:
    base = slugify(title)[:140]
    return f"{base}-{url_hash[:8]}"


async def sync_and_upsert(db: Session) -> dict:
    """
    Logique partagée : RSS -> upsert MySQL.
    Dédoublonnage : UNIQUE(url_hash).
    """
    items = await fetch_and_parse_rss(settings.google_news_rss_url)
    if not items:
        return {"inserted": 0, "total_fetched": 0}

    rows = []
    for it in items:
        slug = _build_slug(it["title"], it["url_hash"])
        rows.append(
            {
                "title": it["title"],
                "original_url": it["original_url"],
                "url_hash": it["url_hash"],
                "slug": slug,
                "source": it["source"],
                "published_at": it["published_at"],
                "excerpt": it["excerpt"],
                "updated_at": func.now(),
            }
        )

    stmt = mysql_insert(Article).values(rows)

    # MariaDB/MySQL: ON DUPLICATE KEY UPDATE
    stmt = stmt.on_duplicate_key_update(
        title=stmt.inserted.title,
        source=stmt.inserted.source,
        published_at=stmt.inserted.published_at,
        excerpt=stmt.inserted.excerpt,
        updated_at=func.now(),
    )

    result = db.execute(stmt)
    db.commit()

    inserted = result.rowcount or 0
    return {"inserted": inserted, "total_fetched": len(rows)}


async def scheduled_sync_once() -> None:
    """
    Utilisé par le scheduler : ouvre/ferme sa propre session DB.
    """
    db = SessionLocal()
    try:
        await sync_and_upsert(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1) Init DB schema (MVP)
    Base.metadata.create_all(bind=engine)
    print("INFO: DB schema OK.")

    # 2) Optionnel : autosync
    scheduler = None
    if settings.auto_sync_enabled:
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            from apscheduler.triggers.interval import IntervalTrigger
        except Exception:
            print("WARNING: APScheduler not installed; AUTO_SYNC disabled.")
        else:
            scheduler = BackgroundScheduler(timezone="UTC")
            scheduler.add_job(
                lambda: __import__("asyncio").run(scheduled_sync_once()),
                IntervalTrigger(minutes=settings.auto_sync_minutes),
                max_instances=1,
                coalesce=True,
            )
            scheduler.start()
            print(f"INFO: AUTO_SYNC enabled every {settings.auto_sync_minutes} minutes.")

    # expose scheduler in app.state if needed
    app.state.scheduler = scheduler

    try:
        yield
    finally:
        if scheduler:
            scheduler.shutdown(wait=False)
            print("INFO: AUTO_SYNC stopped.")


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.get("/")
def home():
    return JSONResponse(
        {
            "message": "Welcome to News Blog API",
            "endpoints": [
                "/health",
                "/db/health",
                "/news/live",
                "/sync",
                "/news",
                "/news/{slug}",
                "/go/{slug}",
                "/docs",
            ],
        }
    )


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.get("/sw.js")
def sw():
    return Response(status_code=204)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "env": settings.environment}


@app.get("/db/health")
def db_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    now = db.execute(text("SELECT NOW()")).scalar_one()
    return {"status": "ok", "db_time": str(now)}


@app.get("/news/live")
async def news_live():
    items = await fetch_and_parse_rss(settings.google_news_rss_url)
    return {"count": len(items), "items": items}


@app.post("/sync")
async def sync_news(db: Session = Depends(get_db)):
    return await sync_and_upsert(db)


@app.get("/news")
def news_from_db(limit: int = Query(30, ge=1, le=200), db: Session = Depends(get_db)):
    # MariaDB: pas de NULLS LAST => on simule:
    # ORDER BY (published_at IS NULL) ASC, published_at DESC, id DESC
    items = (
        db.query(Article)
        .order_by(Article.published_at.is_(None), Article.published_at.desc(), Article.id.desc())
        .limit(limit)
        .all()
    )

    base = settings.public_site_url.rstrip("/")
    return {
        "count": len(items),
        "items": [
            {
                "id": a.id,
                "title": a.title,
                "slug": a.slug,
                "source": a.source,
                "published_at": a.published_at.isoformat() if a.published_at else None,
                "excerpt": a.excerpt,
                "local_url": f"{base}/news/{a.slug}",
                "source_url": a.original_url,
            }
            for a in items
        ],
    }


@app.get("/news/{slug}")
def news_detail(slug: str, db: Session = Depends(get_db)):
    a = db.query(Article).filter(Article.slug == slug).first()
    if not a:
        raise HTTPException(status_code=404, detail="Not found")

    base = settings.public_site_url.rstrip("/")
    return {
        "id": a.id,
        "title": a.title,
        "slug": a.slug,
        "source": a.source,
        "published_at": a.published_at.isoformat() if a.published_at else None,
        "excerpt": a.excerpt,
        "summary": a.summary,
        "local_url": f"{base}/news/{a.slug}",
        "source_url": a.original_url,
    }


@app.get("/go/{slug}")
def go_to_source(slug: str, db: Session = Depends(get_db)):
    a = db.query(Article).filter(Article.slug == slug).first()
    if not a:
        raise HTTPException(status_code=404, detail="Not found")
    return RedirectResponse(url=a.original_url, status_code=302)

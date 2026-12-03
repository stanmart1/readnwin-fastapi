from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from pydantic import ValidationError
from contextlib import asynccontextmanager
from core.error_handlers import (
    http_exception_handler,
    validation_exception_handler,
    sqlalchemy_exception_handler,
    general_exception_handler
)
from core.config import settings
from logging_config import setup_logging
# Database tables will be created when first accessed


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    # Fail fast on insecure production configuration.
    if settings.is_production:
        weak = []
        if settings.secret_key.startswith("dev-") or len(settings.secret_key) < 32:
            weak.append("SECRET_KEY")
        if settings.csrf_secret_key.startswith("dev-") or len(settings.csrf_secret_key) < 32:
            weak.append("CSRF_SECRET_KEY")
        if weak:
            raise RuntimeError(
                "Insecure production configuration; set strong values for: "
                + ", ".join(weak)
            )
        if not settings.redis_url:
            print("⚠️  REDIS_URL is not set; rate limiting falls back to in-memory state")

    # Startup
    try:
        # Setup custom logging to reduce 401 noise
        setup_logging()

        from core.database import engine, Base, get_db, test_database_connection

        # Test database connection first
        if not test_database_connection():
            print("❌ Database connection failed - API starting in limited mode")
            yield
            return

        # Import all models to ensure they're registered
        from models import user, role, book, order, cart, contact, contact_settings, blog, faq, portfolio, review, notification, reading_session, user_library, auth_log, payment, payment_settings, shipping, enhanced_shopping, email, email_templates, author, about_content, email_gateway, reader_settings, achievement, system_settings, token_blacklist, security_log, reading, audit_log

        # Prefer Alembic migrations as the source of truth (see AUTO_CREATE_TABLES).
        if settings.auto_create_tables:
            Base.metadata.create_all(bind=engine)
            print("✅ Database tables created successfully")
        else:
            print("ℹ️  AUTO_CREATE_TABLES disabled - relying on Alembic migrations")

        # Initialize default achievements
        try:
            from services.achievement_service import initialize_default_achievements
            db = next(get_db())
            try:
                initialize_default_achievements(db)
            finally:
                db.close()
        except Exception as e:
            print(f"⚠️  Achievement initialization skipped: {e}")

        # Initialize system settings
        try:
            from init_system_settings import init_system_settings
            init_system_settings()
        except Exception as e:
            print(f"⚠️  System settings initialization skipped: {e}")

        # Start background scheduler for token cleanup (optional)
        try:
            from services.scheduler import start_scheduler
            start_scheduler()
            print("✅ Background scheduler started")
        except Exception as e:
            print(f"⚠️  Scheduler not available: {e}")

        # Initialize Redis connection (optional)
        try:
            from services.redis_service import get_redis_client
            redis_client = get_redis_client()
            if redis_client:
                print("✅ Redis connected successfully")
            else:
                print("⚠️  Redis connection failed - using fallback")
        except Exception as e:
            print(f"⚠️  Redis not available: {e}")

    except Exception as e:
        print(f"❌ Startup error: {str(e)[:100]}")
        print("🔄 API will run in limited mode")

    yield

    # Shutdown
    try:
        from services.scheduler import stop_scheduler
        stop_scheduler()
        print("✅ Background scheduler stopped")
    except Exception:
        pass


app = FastAPI(
    title="ReadnWin API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

# Security middleware
from middleware.xss_protection import XSSProtectionMiddleware
app.add_middleware(XSSProtectionMiddleware)

# HTTPS redirect middleware for production
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse

class HTTPSRedirectMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        # Check if request is coming through a proxy with HTTPS
        forwarded_proto = request.headers.get("x-forwarded-proto")
        if forwarded_proto == "https":
            # Store the original scheme for redirects
            request.scope["scheme"] = "https"
        response = await call_next(request)
        # Fix redirect responses to use HTTPS in production
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get("location")
            if location and forwarded_proto == "https" and location.startswith("http://"):
                response.headers["location"] = location.replace("http://", "https://", 1)
        return response

app.add_middleware(HTTPSRedirectMiddleware)

# CORS configuration
# Production defaults to the real site; development defaults to localhost.
import os
allowed_origins = [settings.frontend_url]
if settings.is_production:
    allowed_origins.extend(["https://readnwin.com", "https://www.readnwin.com"])
else:
    allowed_origins.extend(["http://localhost:3000", "http://127.0.0.1:3000"])

# Add any additional origins from environment
additional_origins = os.getenv("ADDITIONAL_CORS_ORIGINS", "")
if additional_origins:
    for origin in additional_origins.split(","):
        origin = origin.strip()
        if origin and origin not in allowed_origins:
            allowed_origins.append(origin)

# De-duplicate while preserving order
allowed_origins = list(dict.fromkeys(allowed_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Origin", "X-Requested-With", "X-CSRF-Token"],
)

# Serve uploaded files using StorageManager
from core.storage import storage

try:
    storage.base_dir.mkdir(parents=True, exist_ok=True)
except OSError as exc:
    print(f"⚠️ Storage directory unavailable ({storage.base_dir}): {exc}")

if storage.base_dir.is_dir():
    app.mount(storage.url_prefix, StaticFiles(directory=str(storage.base_dir)), name="storage")
else:
    print("⚠️ Uploads disabled: storage directory is not available")

# Register exception handlers
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(ValidationError, validation_exception_handler)
app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

from routers import (
    auth, auth_log, books, cart, checkout, payment_verification, orders, orders_enhanced, admin, blog, contact,
    faq, user, about, portfolio, reviews, rbac, users, dashboard, reading_goals,
    reading, reading_enhanced, admin_enhanced, admin_email,
    analytics, payment, shopping_enhanced, testing, ereader, ereader_enhanced, upload,
    reader_settings, payment_settings, shipping, admin_shipping, admin_payment_settings, admin_reviews, admin_reports, admin_notifications, admin_email_templates, admin_authors_categories, test_simple, admin_books, receipts, user_library, flutterwave, bank_transfer, payment_completion, user_activation, email, admin_works, works, admin_blog, admin_email_test, admin_email_categories, admin_email_functions, admin_stats_fast, images, admin_system_settings, admin_payment_proofs, csrf, testimonials, admin_user_analytics, admin_users_mgmt, admin_stats_dashboard, admin_library, admin_cache, payment_callback, admin_image_optimization, debug_storage
)

# Import optional routers
try:
    from routers import admin_maintenance
except ImportError:
    admin_maintenance = None

try:
    from routers import admin_redis
except ImportError:
    admin_redis = None

# Import new comprehensive analytics router
try:
    from routers import analytics_comprehensive
except ImportError:
    analytics_comprehensive = None

# Authentication and Authorization
app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(auth_log.router, prefix="/auth", tags=["auth"])
app.include_router(rbac.router, prefix="/rbac", tags=["rbac"])
app.include_router(csrf.router, prefix="/auth", tags=["auth"])

# Enhanced Features
app.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
app.include_router(reading_goals.router, prefix="/reading-goals", tags=["reading-goals"])
app.include_router(reading_enhanced.router, tags=["reading"])
app.include_router(admin_enhanced.router, prefix="/admin", tags=["admin"])
app.include_router(admin_email.router, tags=["admin"])
app.include_router(orders_enhanced.router, prefix="/orders", tags=["orders"])
app.include_router(shopping_enhanced.router, prefix="/shopping", tags=["shopping"])
app.include_router(analytics.router, tags=["analytics"])
if analytics_comprehensive:
    app.include_router(analytics_comprehensive.router, tags=["analytics"])
app.include_router(user.router, prefix="/user", tags=["user"])
app.include_router(user_library.router, tags=["user-library"])

# Image Optimization
app.include_router(images.router, tags=["images"])

# Core Features
app.include_router(books.router, prefix="/api/books", tags=["books"])
app.include_router(ereader.router, tags=["ereader"])
app.include_router(ereader_enhanced.router, tags=["ereader-enhanced"])
app.include_router(reader_settings.router, tags=["reader"])
app.include_router(cart.router, tags=["cart"])
app.include_router(checkout.router, tags=["checkout"])
app.include_router(payment_verification.router, prefix="/payment", tags=["payment"])
app.include_router(orders.router, prefix="/orders", tags=["orders"])
app.include_router(reading.router, tags=["reading"])
app.include_router(payment.router, tags=["payment"])
app.include_router(flutterwave.router, tags=["payment"])
app.include_router(bank_transfer.router, tags=["payment"])
app.include_router(payment_completion.router, tags=["payment"])
app.include_router(payment_callback.router, tags=["payment"])
app.include_router(upload.router, tags=["upload"])

# Admin Features
app.include_router(admin.router, prefix="/admin", tags=["admin"])
app.include_router(admin_users_mgmt.router, tags=["admin"])
app.include_router(admin_stats_dashboard.router, tags=["admin"])
app.include_router(admin_user_analytics.router, tags=["admin"])
app.include_router(admin_payment_proofs.router, prefix="/admin", tags=["admin"])
app.include_router(admin_stats_fast.router, prefix="/admin/stats", tags=["admin"])
app.include_router(admin_books.router, tags=["admin"])
app.include_router(admin_library.router, tags=["admin"])
app.include_router(admin_payment_settings.router, tags=["admin"])
app.include_router(payment_settings.router, tags=["payment"])  # Public endpoints
app.include_router(shipping.router, tags=["shipping"])
app.include_router(admin_shipping.router, tags=["admin"])
app.include_router(admin_reviews.router, tags=["admin"])
app.include_router(admin_reports.router, tags=["admin"])
app.include_router(admin_notifications.router, tags=["admin"])
app.include_router(admin_email_templates.router, tags=["admin"])
app.include_router(admin_email_test.router, prefix="/admin/email-templates", tags=["admin"])
app.include_router(admin_email_categories.router, tags=["admin"])
app.include_router(admin_email_functions.router, tags=["admin"])
app.include_router(admin_system_settings.router, tags=["admin"])
app.include_router(admin_cache.router, tags=["admin"])
app.include_router(admin_image_optimization.router, tags=["admin"])
app.include_router(admin_authors_categories.router, tags=["admin"])
if settings.debug_routes_enabled:
    app.include_router(test_simple.router, tags=["admin"])
app.include_router(receipts.router, prefix="/admin", tags=["admin"])
app.include_router(admin_works.router, tags=["admin"])
app.include_router(works.router, prefix="/api", tags=["public"])
app.include_router(testimonials.router, prefix="/api", tags=["public"])
app.include_router(admin_blog.router, tags=["admin"])
if admin_maintenance:
    app.include_router(admin_maintenance.router, tags=["admin"])
if admin_redis:
    app.include_router(admin_redis.router, tags=["admin"])
app.include_router(users.router, prefix="/users", tags=["users"])

# User Features
app.include_router(contact.router, prefix="/api/contact", tags=["contact"])
app.include_router(user_activation.router, tags=["user"])
app.include_router(email.router, tags=["email"])

# Content Features
app.include_router(blog.router, prefix="/api/blog", tags=["blog"])
app.include_router(about.router, prefix="/api/about", tags=["about"])
app.include_router(portfolio.router, prefix="/portfolio", tags=["portfolio"])
app.include_router(reviews.router, prefix="/reviews", tags=["reviews"])
app.include_router(faq.router, prefix="/api/faq", tags=["faq"])

# Testing (only when explicitly enabled outside production)
if settings.debug_routes_enabled:
    app.include_router(testing.router, prefix="/testing", tags=["testing"])

# Debug endpoints (only when explicitly enabled outside production)
if settings.debug_routes_enabled:
    app.include_router(debug_storage.router, tags=["debug"])

@app.get("/")
def read_root():
    return {"message": "ReadnWin API is running"}

@app.get("/health")
def health_check():
    """Health check endpoint for API status - always returns success"""
    from datetime import datetime
    try:
        # Try to check database connection
        from core.database import test_database_connection
        db_status = "connected" if test_database_connection() else "disconnected"
    except Exception:
        db_status = "unknown"
    
    return {
        "status": "healthy",
        "message": "ReadnWin API is running",
        "database": db_status,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
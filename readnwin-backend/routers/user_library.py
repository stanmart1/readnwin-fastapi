from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Dict, Any
from core.storage import storage
from core.database import get_db
from core.security import get_current_user_from_token
from models.user_library import UserLibrary
from models.book import Book
from models.order import Order, OrderItem
from models.payment import Payment, PaymentStatus
from models.reading_session import ReadingSession
from sqlalchemy import desc

router = APIRouter(prefix="/user", tags=["library"])

@router.post("/library/add-ebooks-from-order/{order_id}")
async def add_ebooks_to_library(
    order_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_from_token)
):
    """Add eBooks from completed order to user library"""
    # Verify order belongs to user and payment is completed
    order = db.query(Order).filter(
        Order.id == order_id,
        Order.user_id == current_user.id
    ).first()
    
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check if payment is completed
    payment = db.query(Payment).filter(
        Payment.order_id == order_id,
        Payment.status == PaymentStatus.COMPLETED
    ).first()
    
    if not payment:
        raise HTTPException(status_code=400, detail="Payment not completed")
    
    # Get eBooks from order items
    ebook_items = db.query(OrderItem).join(Book).filter(
        OrderItem.order_id == order_id,
        Book.format == "ebook"
    ).all()
    
    added_books = []
    for item in ebook_items:
        # Check if already in library
        existing = db.query(UserLibrary).filter(
            UserLibrary.user_id == current_user.id,
            UserLibrary.book_id == item.book_id
        ).first()
        
        if not existing:
            library_item = UserLibrary(
                user_id=current_user.id,
                book_id=item.book_id,
                status="unread"
            )
            db.add(library_item)
            added_books.append(item.book.title)
    
    db.commit()
    return {"message": f"Added {len(added_books)} eBooks to library", "books": added_books}

@router.put("/library/{book_id}/favorite")
async def toggle_favorite(
    book_id: int,
    is_favorite: bool,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_from_token)
):
    """Toggle favorite status for a book in user's library"""
    library_item = db.query(UserLibrary).filter(
        UserLibrary.user_id == current_user.id,
        UserLibrary.book_id == book_id
    ).first()
    
    if not library_item:
        raise HTTPException(status_code=404, detail="Book not found in library")
    
    # Add is_favorite field if it doesn't exist (would need migration)
    # For now, we'll store in a separate table or use status field
    library_item.status = "favorite" if is_favorite else "unread"
    db.commit()
    
    return {"success": True, "is_favorite": is_favorite}

@router.delete("/library/cleanup-orphaned")
async def cleanup_orphaned_entries(
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_from_token)
):
    """Remove orphaned library entries that reference non-existent books"""
    # Find orphaned entries
    orphaned_entries = db.query(UserLibrary).outerjoin(Book).filter(
        UserLibrary.user_id == current_user.id,
        Book.id.is_(None)
    ).all()
    
    if not orphaned_entries:
        return {"message": "No orphaned entries found", "cleaned_count": 0}
    
    # Delete orphaned entries
    orphaned_ids = [entry.id for entry in orphaned_entries]
    deleted_count = db.query(UserLibrary).filter(
        UserLibrary.id.in_(orphaned_ids)
    ).delete(synchronize_session=False)
    
    db.commit()
    
    return {
        "message": f"Cleaned up {deleted_count} orphaned library entries",
        "cleaned_count": deleted_count
    }
@router.delete("/library/{library_item_id}")
async def remove_from_library(
    library_item_id: int,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user_from_token)
):
    """Remove a book from user's library"""
    library_item = db.query(UserLibrary).filter(
        UserLibrary.id == library_item_id,
        UserLibrary.user_id == current_user.id
    ).first()
    
    if not library_item:
        raise HTTPException(status_code=404, detail="Book not found in your library")
    
    db.delete(library_item)
    db.commit()
    
    return {"success": True, "message": "Book removed from library"}


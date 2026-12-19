from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.auth import get_current_user
from app.database import get_db
from app.models import FavoritePlace, User
from app.schemas import FavoritePlaceCreate, FavoritePlaceOut


router = APIRouter(prefix="/api/favorites", tags=["favorites"])


@router.get("", response_model=list[FavoritePlaceOut])
def list_favorites(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(FavoritePlace)
        .filter(FavoritePlace.user_id == current_user.id)
        .order_by(FavoritePlace.created_at.desc())
        .all()
    )


@router.post("", response_model=FavoritePlaceOut, status_code=status.HTTP_201_CREATED)
def add_favorite(
    payload: FavoritePlaceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fav = FavoritePlace(
        user_id=current_user.id,
        trip_id=payload.trip_id,
        place_type=payload.place_type,
        name=payload.name.strip(),
        address=payload.address.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        rating=payload.rating,
        website=payload.website.strip(),
        source=payload.source,
    )
    db.add(fav)
    db.commit()
    db.refresh(fav)
    return fav


@router.delete("/{fav_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_favorite(
    fav_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fav = (
        db.query(FavoritePlace)
        .filter(FavoritePlace.id == fav_id, FavoritePlace.user_id == current_user.id)
        .first()
    )
    if not fav:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Favorite not found")
    db.delete(fav)
    db.commit()

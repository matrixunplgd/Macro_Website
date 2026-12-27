from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..engine.rotation import rotation
from ..models import User
from ..security import current_user
from ..services import data

router = APIRouter(tags=["market"])


@router.get("/rotation")
def get_rotation(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return rotation(data.series(db, "fx"))

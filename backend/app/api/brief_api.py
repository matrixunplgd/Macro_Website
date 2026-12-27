import json
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends

from ..engine.brief import build
from ..models import User
from ..security import current_user

router = APIRouter(tags=["market"])
DATA = Path(__file__).resolve().parent.parent / "brief_data" / "brief.json"


@router.get("/brief")
def get_brief(user: User = Depends(current_user)):
    return build(json.loads(DATA.read_text(encoding="utf-8")), date.today())

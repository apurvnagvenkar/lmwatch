from fastapi import APIRouter
from ..devices import DEVICES

router = APIRouter()


@router.get("/api/devices")
def list_devices():
    return DEVICES

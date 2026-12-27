"""Per-device authenticated heartbeat gateway, isolated from tenant bearer tokens."""
import hashlib
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.platform_models import PlatformDevice
from app.tenancy import platform_session

router = APIRouter(prefix="/device-gateway", tags=["设备心跳网关"])


class DeviceHeartbeat(BaseModel):
    firmware_version: str = Field(min_length=1, max_length=64)
    uptime_seconds: int | None = Field(default=None, ge=0, le=2_147_483_647)


@router.post("/{device_uid}/heartbeat")
def receive_device_heartbeat(
    device_uid: str,
    payload: DeviceHeartbeat,
    x_device_key: str | None = Header(default=None, alias="X-Device-Key"),
):
    if not x_device_key or len(x_device_key) < 32 or len(x_device_key) > 128:
        raise HTTPException(status_code=401, detail="设备身份验证失败")
    db = platform_session()
    try:
        device = db.query(PlatformDevice).filter(
            PlatformDevice.device_uid == device_uid.strip().upper()
        ).with_for_update().one_or_none()
        if device is None:
            raise HTTPException(status_code=404, detail="设备不存在")
        if device.status != "ACTIVE":
            raise HTTPException(status_code=403, detail="设备未激活或已解绑")
        if not device.api_key_hash:
            raise HTTPException(status_code=401, detail="设备尚未配置有效密钥")
        supplied_hash = hashlib.sha256(x_device_key.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(device.api_key_hash, supplied_hash):
            raise HTTPException(status_code=401, detail="设备身份验证失败")
        firmware_version = payload.firmware_version.strip()
        if not firmware_version:
            raise HTTPException(status_code=422, detail="固件版本不能为空")
        now = datetime.now(timezone.utc)
        device.last_seen_at = now
        device.firmware_version = firmware_version
        device.heartbeat_count = (device.heartbeat_count or 0) + 1
        device.updated_at = now
        db.commit()
        return {
            "accepted": True,
            "device_uid": device.device_uid,
            "server_time": now,
            "last_seen_at": device.last_seen_at,
            "heartbeat_count": device.heartbeat_count,
            "next_heartbeat_seconds": 60,
        }
    except HTTPException:
        db.rollback()
        raise
    finally:
        db.close()

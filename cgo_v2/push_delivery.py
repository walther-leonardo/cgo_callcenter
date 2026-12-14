"""Optional VAPID configuration; private key stays on the host, not in API/Flutter."""
import base64
from dataclasses import dataclass
from io import StringIO
import json
from pathlib import Path
import re

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .auth import AccessError


@dataclass(frozen=True)
class PushSettings:
    private_key_path: Path
    subject: str

    @classmethod
    def from_file(cls,path):
        from dotenv import dotenv_values
        keys = {"CGO_V2_VAPID_PRIVATE_KEY_PATH","CGO_V2_VAPID_SUBJECT"}
        selected = []
        with Path(path).open(encoding="utf-8-sig") as file:
            for line in file:
                match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=",line)
                if match and match[1] in keys: selected.append(line)
        values = dotenv_values(stream=StringIO("".join(selected)),interpolate=False)
        result = cls(Path(values.get("CGO_V2_VAPID_PRIVATE_KEY_PATH") or ""),values.get("CGO_V2_VAPID_SUBJECT") or "")
        if not result.private_key_path.is_file() or not result.subject.startswith(("mailto:","https://")):
            raise AccessError(422,"Configuración de notificaciones incompleta")
        from py_vapid import Vapid,VapidException
        try:
            result.public_key()
            Vapid.from_file(str(result.private_key_path)).sign({'sub':result.subject,'aud':'https://fcm.googleapis.com'})
        except (VapidException,ValueError,TypeError):
            raise AccessError(422,'Contacto o clave VAPID incompatible; use mailto: o un origen HTTPS sin ruta') from None
        return result

    def public_key(self):
        private = serialization.load_pem_private_key(self.private_key_path.read_bytes(),password=None)
        if not isinstance(private,ec.EllipticCurvePrivateKey) or not isinstance(private.curve,ec.SECP256R1):
            raise AccessError(422,"Clave de notificación inválida")
        raw = private.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def generate_key(destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    private = ec.generate_private_key(ec.SECP256R1())
    with destination.open("xb") as file:
        file.write(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))


class PushSender:
    def __init__(self,settings): self.settings = settings
    def __call__(self,subscription,payload):
        from pywebpush import webpush,WebPushException
        from requests import RequestException
        # Provider URL was validated before reaching this adapter. No arbitrary text payload.
        try:
            return webpush(subscription_info=subscription,data=json.dumps(payload),vapid_private_key=str(self.settings.private_key_path),
                vapid_claims={"sub":self.settings.subject},timeout=10,ttl=3600,verbose=False,headers={"Topic":payload["tag"]})
        except (WebPushException,RequestException) as error:
            status = getattr(getattr(error,"response",None),"status_code",None)
            failure = PushFailure(status is None or status==429 or status>=500,status)
            raise failure from None


class PushFailure(Exception):
    def __init__(self,recoverable,status_code=None):
        super().__init__("push_delivery_failed")
        self.code,self.recoverable = "push_delivery_failed",recoverable
        self.status_code=status_code if isinstance(status_code,int) and 100<=status_code<=599 else None

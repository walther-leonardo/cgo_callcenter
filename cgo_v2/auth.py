"""Local identity service. No integration credentials or production imports."""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
import re
from dataclasses import dataclass
from typing import Callable

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .permissions import Principal
from .storage import DatabaseSet


class AccessError(Exception):
    def __init__(self, status: int, message: str, retry_after: int = 0):
        super().__init__(message)
        self.status, self.message, self.retry_after = status, message, retry_after


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_password(password: str) -> None:
    if not 12 <= len(password) <= 256:
        raise AccessError(422, "La contraseña debe tener entre 12 y 256 caracteres")


def audit(connection, now: int, actor: int | None, action: str, subject: str,
          before=None, after=None):
    connection.execute(
        "INSERT INTO audit_events(occurred_at,actor_user_id,action,subject,before_json,after_json) VALUES (?,?,?,?,?,?)",
        (str(now), actor, action, subject,
         json.dumps(before, ensure_ascii=False) if before is not None else None,
         json.dumps(after, ensure_ascii=False) if after is not None else None),
    )


@dataclass(frozen=True)
class Session:
    principal: Principal
    must_change_password: bool
    token_hash: str


class IdentityService:
    def __init__(self, databases: DatabaseSet, *, clock: Callable[[], float] = time.time,
                 session_seconds: int = 8 * 60 * 60):
        self.databases, self.clock, self.session_seconds = databases, clock, session_seconds
        self.hasher = PasswordHasher()
        self.dummy_hash = self.hasher.hash(secrets.token_urlsafe(32))

    def bootstrap(self, username: str, password: str) -> int:
        """Host-only, first installation. There is deliberately no bootstrap HTTP route."""
        validate_password(password)
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",username):
            raise AccessError(422, "Usuario inválido")
        password_hash = self.hasher.hash(password)
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT count(*) FROM users").fetchone()[0]:
                raise AccessError(409, "La instancia ya tiene usuarios")
            cursor = connection.execute(
                "INSERT INTO users(username,password_hash,role,created_at) VALUES (?,?,?,?)",
                (username.strip(), password_hash, "superadmin", str(int(self.clock()))),
            )
            user_id = cursor.lastrowid
            audit(connection, int(self.clock()), user_id, "bootstrap", f"user:{user_id}")
            connection.commit()
            return user_id

    def _verify(self, password_hash: str, password: str) -> bool:
        try:
            return self.hasher.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False

    def login(self, username: str, password: str, address: str) -> dict:
        now = int(self.clock())
        username = username.strip().lower()
        keys = ("user:" + digest(username), "address:" + digest(address))
        failure = None
        result = None
        # Serialize throttle check and increment across API workers/restarts.
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            for key in keys:
                row = connection.execute("SELECT blocked_until FROM login_limits WHERE key=?", (key,)).fetchone()
                if row and row[0] > now:
                    raise AccessError(429, "Demasiados intentos; vuelva a intentar", row[0] - now)
            row = connection.execute(
                "SELECT id,password_hash,active,must_change_password FROM users WHERE username=? COLLATE NOCASE",
                (username,),
            ).fetchone()
            valid = self._verify(row[1] if row else self.dummy_hash, password)
            if not row or not valid or not row[2]:
                for key in keys:
                    limit = connection.execute("SELECT window_start,failures FROM login_limits WHERE key=?", (key,)).fetchone()
                    start, failures = limit if limit and now - limit[0] < 900 else (now, 0)
                    failures += 1
                    connection.execute(
                        "INSERT INTO login_limits(key,window_start,failures,blocked_until) VALUES (?,?,?,?) "
                        "ON CONFLICT(key) DO UPDATE SET window_start=excluded.window_start,failures=excluded.failures,blocked_until=excluded.blocked_until",
                        (key, start, failures, now + 900 if failures >= 5 else 0),
                    )
                audit(connection, now, None, "login_failed", "authentication")
                failure = AccessError(401, "Credenciales inválidas")
            else:
                token = secrets.token_urlsafe(32)
                connection.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
                connection.execute("INSERT INTO sessions VALUES (?,?,?,?)",
                                   (digest(token), row[0], now, now + self.session_seconds))
                # Keep the address counter: successes for one account must not reset a spray attack.
                connection.execute("DELETE FROM login_limits WHERE key=?", (keys[0],))
                if self.hasher.check_needs_rehash(row[1]):
                    connection.execute("UPDATE users SET password_hash=? WHERE id=?", (self.hasher.hash(password), row[0]))
                audit(connection, now, row[0], "login", f"user:{row[0]}")
                result = dict(access_token=token, token_type="bearer", expires_at=now + self.session_seconds,
                              must_change_password=bool(row[3]))
            connection.commit()
        if failure:
            raise failure
        return result

    def authenticate(self, token: str) -> Session:
        if not token or len(token) > 256:
            raise AccessError(401, "Sesión inválida")
        with self.databases.connect("config") as connection:
            row = connection.execute(
                "SELECT u.id,u.role,u.agent_id,u.must_change_password FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token_hash=? AND s.expires_at>? AND u.active=1", (digest(token), int(self.clock())),
            ).fetchone()
            if not row:
                raise AccessError(401, "Sesión inválida")
            units = frozenset(x[0] for x in connection.execute("SELECT unit FROM user_units WHERE user_id=?", (row[0],)))
            return Session(Principal(row[0], row[1], units, row[2]), bool(row[3]), digest(token))

    def logout(self, session: Session):
        with self.databases.connect("config") as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash=?", (session.token_hash,))
            audit(connection, int(self.clock()), session.principal.user_id, "logout", "session")
            connection.commit()

    def change_password(self, session: Session, current: str, new: str):
        validate_password(new)
        if secrets.compare_digest(current.encode("utf-8"), new.encode("utf-8")):
            raise AccessError(422, "Use una contraseña diferente")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT password_hash FROM users WHERE id=?", (session.principal.user_id,)).fetchone()
            if not self._verify(row[0], current):
                raise AccessError(401, "Credenciales inválidas")
            connection.execute("UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?",
                               (self.hasher.hash(new), session.principal.user_id))
            connection.execute("DELETE FROM sessions WHERE user_id=?", (session.principal.user_id,))
            audit(connection, int(self.clock()), session.principal.user_id, "password_changed", f"user:{session.principal.user_id}")
            connection.commit()

    @staticmethod
    def can_manage(actor: Principal, role: str, units: set[str]) -> bool:
        return actor.role == "superadmin" or (actor.role == "admin" and role in {"supervisor", "viewer"}
                                             and bool(units) and units <= actor.units)

    def create_user(self, actor: Principal, username: str, password: str, role: str,
                    units: set[str], agent_id: int | None) -> int:
        if not self.can_manage(actor, role, units):
            raise AccessError(403, "Acceso denegado")
        if role not in {"superadmin", "admin", "supervisor", "viewer"} or not units <= {"autos", "motos"}:
            raise AccessError(422, "Rol o unidades inválidos")
        if role != "superadmin" and not units:
            raise AccessError(422, "Se requiere una unidad")
        if role == "viewer" and agent_id is None:
            raise AccessError(422, "Viewer requiere agente")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",username):
            raise AccessError(422, "Usuario inválido")
        validate_password(password)
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            if agent_id is not None:
                agent = connection.execute("SELECT primary_unit,active FROM agents WHERE id=?", (agent_id,)).fetchone()
                if not agent or not agent[1] or agent[0] not in units:
                    raise AccessError(422, "Agente no disponible en las unidades solicitadas")
            try:
                cursor = connection.execute(
                    "INSERT INTO users(username,password_hash,role,agent_id,created_at) VALUES (?,?,?,?,?)",
                    (username.strip(), self.hasher.hash(password), role, agent_id, str(int(self.clock()))),
                )
            except sqlite3.IntegrityError:
                raise AccessError(409, "Usuario no disponible") from None
            user_id = cursor.lastrowid
            connection.executemany("INSERT INTO user_units VALUES (?,?)", [(user_id, unit) for unit in sorted(units)])
            audit(connection, int(self.clock()), actor.user_id, "user_created", f"user:{user_id}",
                  after={"role": role, "units": sorted(units), "agent_id": agent_id})
            connection.commit()
            return user_id

    def update_access(self, actor: Principal, user_id: int, role: str, units: set[str],
                      agent_id: int | None, active: bool, reason: str):
        if role not in {"superadmin","admin","supervisor","viewer"} or not units <= {"autos","motos"}:
            raise AccessError(422,"Rol o unidades inválidos")
        if not reason.strip() or (role != "superadmin" and not units) or (role == "viewer" and agent_id is None):
            raise AccessError(422,"Acceso inválido o motivo requerido")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT role,agent_id,active FROM users WHERE id=?",(user_id,)).fetchone()
            existing_units = {r[0] for r in connection.execute("SELECT unit FROM user_units WHERE user_id=?",(user_id,))}
            if not row or not self.can_manage(actor,row[0],existing_units) or not self.can_manage(actor,role,units):
                raise AccessError(403,"Acceso denegado")
            if row[0] == "superadmin" and row[2] and (role != "superadmin" or not active):
                if connection.execute("SELECT count(*) FROM users WHERE role='superadmin' AND active=1 AND id<>?",(user_id,)).fetchone()[0] == 0:
                    raise AccessError(409,"Debe conservar un Superadmin activo")
            if agent_id is not None:
                agent = connection.execute("SELECT primary_unit,active FROM agents WHERE id=?",(agent_id,)).fetchone()
                if not agent or not agent[1] or agent[0] not in units:
                    raise AccessError(422,"Agente no disponible en las unidades solicitadas")
            connection.execute("UPDATE users SET role=?,agent_id=?,active=? WHERE id=?",(role,agent_id,int(active),user_id))
            connection.execute("DELETE FROM user_units WHERE user_id=?",(user_id,))
            connection.executemany("INSERT INTO user_units VALUES (?,?)",[(user_id,unit) for unit in sorted(units)])
            connection.execute("DELETE FROM sessions WHERE user_id=?",(user_id,))
            audit(connection,int(self.clock()),actor.user_id,"user_access_changed",f"user:{user_id}",
                  before={"role":row[0],"agent_id":row[1],"active":bool(row[2]),"units":sorted(existing_units)},
                  after={"role":role,"agent_id":agent_id,"active":active,"units":sorted(units),"reason":reason.strip()})
            connection.commit()

    def reset_password(self, actor: Principal, user_id: int, password: str):
        validate_password(password)
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
            units = {x[0] for x in connection.execute("SELECT unit FROM user_units WHERE user_id=?", (user_id,))}
            # Hide existence outside management scope.
            if not row or not self.can_manage(actor, row[0], units):
                raise AccessError(403, "Acceso denegado")
            connection.execute("UPDATE users SET password_hash=?,must_change_password=1 WHERE id=?",
                               (self.hasher.hash(password), user_id))
            connection.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            audit(connection, int(self.clock()), actor.user_id, "password_reset", f"user:{user_id}")
            connection.commit()

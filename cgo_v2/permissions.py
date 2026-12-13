"""Server-side authorization policy for CGO V2.

An API must obtain Principal from its authenticated server-side session; it
must never accept the role, permitted units or agent ID from request fields.
"""

from dataclasses import dataclass
from typing import FrozenSet, Literal

from .storage import Unit

Role = Literal["superadmin", "admin", "supervisor", "viewer"]
Action = Literal[
    "aggregate", "individual", "export", "targets", "reductions",
    "manual_correction", "business_rules", "users", "admins",
    "schedules", "integration_status", "commission_policy",
    "commission_close", "commission_adjustments", "notifications",
]


@dataclass(frozen=True)
class Principal:
    user_id: int
    role: Role
    units: FrozenSet[Unit]
    agent_id: int | None = None


_UNIT_ACTIONS = frozenset({
    "aggregate", "individual", "export", "targets", "reductions",
    "manual_correction", "business_rules", "users", "notifications",
})
_SUPERVISOR_ACTIONS = frozenset({
    "aggregate", "individual", "export", "targets", "reductions",
    "manual_correction",
})
_VIEWER_ACTIONS = frozenset({"aggregate", "individual"})
_SUPERADMIN_ACTIONS = _UNIT_ACTIONS | frozenset({
    "admins", "schedules", "integration_status", "commission_policy",
    "commission_close", "commission_adjustments",
})


def allowed(
    principal: Principal,
    action: Action,
    unit: Unit,
    *,
    subject_agent_id: int | None = None,
) -> bool:
    """Deny by default, including invalid role/unit/action and unbound viewers."""
    if unit not in ("autos", "motos") or action not in _SUPERADMIN_ACTIONS:
        return False
    if principal.role == "superadmin":
        return True
    if unit not in principal.units:
        return False
    if principal.role == "admin":
        return action in _UNIT_ACTIONS
    if principal.role == "supervisor":
        return action in _SUPERVISOR_ACTIONS
    if principal.role == "viewer":
        if action not in _VIEWER_ACTIONS or principal.agent_id is None:
            return False
        return action != "individual" or subject_agent_id == principal.agent_id
    return False

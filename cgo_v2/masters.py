"""Explicit manual masters and effective-dated identities; no automatic name matching."""
from datetime import date

from .auth import AccessError, audit
from .permissions import Principal, allowed
from .storage import DatabaseSet


def iso_date(value: str) -> str:
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return value
    except (TypeError,ValueError):
        raise AccessError(422, "Fecha ISO inválida") from None


class MasterService:
    def __init__(self, databases: DatabaseSet, clock):
        self.databases, self.clock = databases, clock

    @staticmethod
    def require(actor: Principal, units: set[str]):
        if not units or any(not allowed(actor,"business_rules",unit) for unit in units):
            raise AccessError(403,"Acceso denegado")

    def assign(self, actor: Principal, agent_id: int, unit: str, effective_from: str, reason: str):
        effective_from = iso_date(effective_from)
        if unit not in {"autos","motos"} or not reason.strip():
            raise AccessError(422,"Unidad y motivo requeridos")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            agent = connection.execute("SELECT primary_unit FROM agents WHERE id=? AND active=1",(agent_id,)).fetchone()
            if not agent:
                raise AccessError(404,"Agente no encontrado")
            units = {row[0] for row in connection.execute("SELECT unit FROM agent_authorized_units WHERE agent_id=?",(agent_id,))}
            self.require(actor,units | {agent[0],unit})
            if unit not in units:
                raise AccessError(422,"Agente no autorizado en la unidad")
            if connection.execute("SELECT 1 FROM agent_assignments WHERE agent_id=? AND effective_from=?",(agent_id,effective_from)).fetchone():
                raise AccessError(409,"La asignación de esa fecha ya existe; conservar historial")
            connection.execute("INSERT INTO agent_assignments VALUES (?,?,?,?,?)",
                               (agent_id,effective_from,unit,actor.user_id,reason.strip()))
            audit(connection,int(self.clock()),actor.user_id,"agent_assignment_created",f"agent:{agent_id}",
                  after={"unit":unit,"effective_from":effective_from,"reason":reason.strip()})
            connection.commit()

    def primary_unit(self, agent_id: int, on_date: str) -> str | None:
        iso_date(on_date)
        with self.databases.connect("config") as connection:
            row = connection.execute(
                "SELECT unit FROM agent_assignments WHERE agent_id=? AND effective_from<=? ORDER BY effective_from DESC LIMIT 1",
                (agent_id,on_date),
            ).fetchone()
        # No backfilling of history with current assignment.
        return row[0] if row else None

    def map_identifier(self, actor: Principal, source: str, external_id: str, effective_from: str,
                       effective_to: str | None, reason: str, agent_id: int | None = None,
                       workshop_id: int | None = None) -> int:
        iso_date(effective_from)
        if effective_to is not None:
            iso_date(effective_to)
        if ((agent_id is None) == (workshop_id is None) or source not in {"clearmechanic","cloudtalk","databricks","tidb"}
            or not external_id.strip() or len(external_id) > 200 or not reason.strip()
            or (effective_to is not None and effective_to <= effective_from)):
            raise AccessError(422,"Mapeo inválido")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            if agent_id is not None:
                agent = connection.execute("SELECT primary_unit FROM agents WHERE id=? AND active=1",(agent_id,)).fetchone()
                if not agent:
                    raise AccessError(404,"Agente no encontrado")
                units = {r[0] for r in connection.execute("SELECT unit FROM agent_authorized_units WHERE agent_id=?",(agent_id,))} | {agent[0]}
            else:
                row = connection.execute("SELECT unit FROM workshops WHERE id=? AND active=1",(workshop_id,)).fetchone()
                if not row:
                    raise AccessError(404,"Taller no encontrado")
                units = {row[0]}
            self.require(actor,units)
            # Distinct namespaces for agent IDs and workshop IDs. Intervals are [from,to).
            overlaps = connection.execute(
                "SELECT 1 FROM source_mappings WHERE source=? AND external_id=? "
                "AND (agent_id IS NOT NULL)=? AND effective_from<? AND (effective_to IS NULL OR effective_to>?) LIMIT 1",
                (source,external_id.strip(),int(agent_id is not None),effective_to or "9999-12-31",effective_from),
            ).fetchone()
            if overlaps:
                raise AccessError(409,"Identificador ambiguo o duplicado en la vigencia")
            cursor = connection.execute(
                "INSERT INTO source_mappings(source,external_id,agent_id,workshop_id,effective_from,effective_to,actor_user_id,reason) VALUES (?,?,?,?,?,?,?,?)",
                (source,external_id.strip(),agent_id,workshop_id,effective_from,effective_to,actor.user_id,reason.strip()),
            )
            mapping_id = cursor.lastrowid
            audit(connection,int(self.clock()),actor.user_id,"mapping_created",f"mapping:{mapping_id}",
                  after={"source":source,"external_id":external_id.strip(),"agent_id":agent_id,"workshop_id":workshop_id,
                         "effective_from":effective_from,"effective_to":effective_to,"reason":reason.strip()})
            connection.commit()
            return mapping_id

    def resolve(self, source: str, external_id: str, on_date: str, entity: str) -> int | None:
        iso_date(on_date)
        if entity not in {"agent","workshop"}:
            raise ValueError("Unknown entity")
        column = "agent_id" if entity == "agent" else "workshop_id"
        with self.databases.connect("config") as connection:
            rows = connection.execute(
                f"SELECT {column} FROM source_mappings WHERE source=? AND external_id=? AND {column} IS NOT NULL "
                "AND effective_from<=? AND (effective_to IS NULL OR effective_to>?)",
                (source,external_id,on_date,on_date),
            ).fetchall()
        if len(rows) > 1:
            raise AccessError(409,"Mapeo ambiguo; requiere revisión")
        return rows[0][0] if rows else None

    def end_mapping(self, actor: Principal, mapping_id: int, effective_to: str, reason: str):
        iso_date(effective_to)
        if not reason.strip():
            raise AccessError(422,"Motivo requerido")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT source,external_id,agent_id,workshop_id,effective_from,effective_to FROM source_mappings WHERE id=?",
                (mapping_id,),
            ).fetchone()
            if not row:
                raise AccessError(404,"Mapeo no encontrado")
            source,external_id,agent_id,workshop_id,start,old_end = row
            if effective_to <= start or (old_end is not None and effective_to > old_end):
                raise AccessError(422,"Solo se permite acortar/cerrar la vigencia conservando el inicio")
            if agent_id is not None:
                agent = connection.execute("SELECT primary_unit FROM agents WHERE id=?",(agent_id,)).fetchone()
                units = {r[0] for r in connection.execute("SELECT unit FROM agent_authorized_units WHERE agent_id=?",(agent_id,))} | {agent[0]}
            else:
                units = {connection.execute("SELECT unit FROM workshops WHERE id=?",(workshop_id,)).fetchone()[0]}
            self.require(actor,units)
            connection.execute("UPDATE source_mappings SET effective_to=? WHERE id=?",(effective_to,mapping_id))
            audit(connection,int(self.clock()),actor.user_id,"mapping_ended",f"mapping:{mapping_id}",
                  before={"effective_to":old_end},after={"effective_to":effective_to,"reason":reason.strip()})
            connection.commit()

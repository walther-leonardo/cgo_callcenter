"""Canonical historical contracts with explicit identities; no automatic name matching."""
from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo
import pandas as pd

from .tidb import CollectorError

CITA_FIELDS=['id_cita','appointment_number','placa_normalizada','fecha_cita','fecha_hora_cita_lima','fecha_creacion_lima','agente','agent_id','motivos','canal_agenda','status']


@dataclass(frozen=True)
class MasterSnapshot:
    mappings: tuple
    workshop_units: dict
    agent_units: dict

    @classmethod
    def capture(cls,databases):
        with databases.connect('config') as connection:
            mappings=tuple(connection.execute('SELECT source,external_id,agent_id,workshop_id,effective_from,effective_to FROM source_mappings'))
            workshop_units=dict(connection.execute('SELECT id,unit FROM workshops'))
            units={}
            for agent,unit in connection.execute('SELECT agent_id,unit FROM agent_authorized_units'): units.setdefault(agent,set()).add(unit)
        return cls(mappings,workshop_units,units)

    def resolve(self,source,external,day,entity):
        if type(day) is not date: return None
        index=2 if entity=='agent' else 3
        values=[row[index] for row in self.mappings if row[0]==source and row[1]==str(external) and row[index] is not None and row[4]<=day.isoformat() and (row[5] is None or day.isoformat()<row[5])]
        if len(values)>1: raise CollectorError('source_mapping_ambiguous')
        return values[0] if values else None


def normalize_autos_appointments(raw,masters):
    from scripts.diagnostico_efectividad_databricks import consolidar_citas,construir_universo_operativo_citas
    if raw.empty: return pd.DataFrame(columns=CITA_FIELDS)
    try:
        logical=consolidar_citas(raw)[0]
        operational=construir_universo_operativo_citas(logical)[0]
    except (ValueError,KeyError,TypeError):
        raise CollectorError('autos_historical_contract') from None
    identities=[]
    for row in operational.itertuples(index=False):
        if not isinstance(row.fecha_cita,date): raise CollectorError('autos_historical_dates')
        workshop=masters.resolve('databricks',row.workshop_id,row.fecha_cita,'workshop')
        if workshop is None: raise CollectorError('historical_workshop_mapping_required')
        if masters.workshop_units.get(workshop)!='autos':
            raise CollectorError('historical_unit_contract')
        created=pd.to_datetime(row.fecha_creacion_lima,errors='coerce')
        agent=masters.resolve('databricks',row.agente,created.date(),'agent') if pd.notna(created) else None
        identities.append(agent if agent is not None and 'autos' in masters.agent_units.get(agent,set()) else None)
    operational=operational.copy();operational['agent_id']=identities
    # Keep the existing business classification and duplicate priorities. Mapping
    # original source identities to internal IDs is a separate, explicit operation.
    return operational[CITA_FIELDS].copy()


def normalize_motos_appointments(records,masters):
    from scripts.diagnostico_efectividad_databricks import normalizar_placa
    output=[]
    def text(value):
        value='' if value is None else str(value).strip()
        return '' if value.lower() in {'vacio','null','n/a','-'} else value
    def local(day,clock):
        if day is None or not text(clock):return pd.NaT
        try:return pd.Timestamp(f'{day} {clock}',tz=ZoneInfo('America/Lima'))
        except (ValueError,TypeError):raise CollectorError('motos_historical_time') from None
    for row in records:
        if row['status'] not in {'scheduled','cancelled','rescheduled'}:raise CollectorError('source_contract')
        if row['status']!='scheduled':continue
        day=row['scheduled_date']
        workshop=masters.resolve('tidb',str(row['branch_id']),day,'workshop')
        if workshop is None:raise CollectorError('historical_workshop_mapping_required')
        if masters.workshop_units.get(workshop)!='motos':raise CollectorError('historical_unit_contract')
        created=row.get('created_date')
        external=('legacy-name:'+text(row.get('legacy_created_by_name'))) if row.get('legacy_id_lg') is not None else text(row.get('created_by_user_id'))
        agent=masters.resolve('tidb',external,created,'agent') if external and external!='legacy-name:' else None
        if agent is not None and 'motos' not in masters.agent_units.get(agent,set()):agent=None
        motives=list(dict.fromkeys(text(row.get(f'service_level_{level}_snapshot')) for level in (1,2,3)))
        output.append(dict(id_cita=str(row['id']),appointment_number=row['id'],placa_normalizada=normalizar_placa(row.get('plate')),
            fecha_cita=day,fecha_hora_cita_lima=local(day,row.get('scheduled_time')),fecha_creacion_lima=local(created,row.get('created_time')),
            creation_date=created.isoformat() if created else None,creation_time_known=bool(created and text(row.get('created_time'))),
            agente=f'agent:{agent}' if agent is not None else f'unmapped:{external or "unknown"}',agent_id=agent,
            motivos=' / '.join(value for value in motives if value),canal_agenda='CALL CENTER' if agent is not None else 'INDETERMINADO',status=row['status']))
    return pd.DataFrame(output,columns=CITA_FIELDS+['creation_date','creation_time_known'])

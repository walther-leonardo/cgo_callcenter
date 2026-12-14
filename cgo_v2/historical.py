"""Publish historical cache only after bounded source reads and graph closure succeed."""
from datetime import date,datetime,timezone
import hashlib
import json

from .databricks import AppointmentReader,AttendanceReader
from .effectiveness import EffectivenessService,mapping_version
from .locking import instance_lock
from .matching_context import complete_context
from .source_normalization import MasterSnapshot,normalize_autos_appointments,normalize_motos_appointments
from .tidb import CollectorError
from .tidb_history import historical_reader


def prepare_autos(databases,start,end):
    if type(start) is not date or type(end) is not date or not date(2026,1,1)<=start<end or (end-start).days>31:
        raise CollectorError('historical_period_bounds')
    with instance_lock(databases.root):
        masters=MasterSnapshot.capture(databases)
        guard=mapping_version(databases,'autos')
    workshop_ids=sorted({row[1] for row in masters.mappings if row[0]=='databricks' and row[3] is not None and masters.workshop_units.get(row[3])=='autos'})
    required={identifier for identifier,unit in masters.workshop_units.items() if unit=='autos'}
    mapped={row[3] for row in masters.mappings if row[0]=='databricks' and row[3] in required}
    if not workshop_ids or not required<=mapped: raise CollectorError('historical_workshop_mapping_required')
    return masters,guard,workshop_ids


def refresh_autos(databases,connection,start,end,*,appointment_reader_factory=AppointmentReader,attendance_reader_factory=AttendanceReader,prepared=None):
    masters,guard,workshop_ids=prepared or prepare_autos(databases,start,end)
    if mapping_version(databases,'autos')!=guard:raise CollectorError('historical_mapping_changed')
    appointments=appointment_reader_factory(connection,workshop_ids)
    attendance=attendance_reader_factory(connection)
    def read_appointments(first,last):
        return normalize_autos_appointments(appointments.read(first,last),masters)
    context=complete_context(start,end,read_appointments,lambda first,last:attendance.presences('autos',first,last))
    return _publish(databases,'autos',context,start,end,guard)


def prepare_motos(databases,start,end):
    if type(start) is not date or type(end) is not date or not date(2026,1,1)<=start<end or (end-start).days>31:
        raise CollectorError('historical_period_bounds')
    with instance_lock(databases.root):
        masters=MasterSnapshot.capture(databases);guard=mapping_version(databases,'motos')
    identifiers={row[1] for row in masters.mappings if row[0]=='tidb' and row[3] is not None and masters.workshop_units.get(row[3])=='motos'}
    required={identifier for identifier,unit in masters.workshop_units.items() if unit=='motos'}
    mapped={row[3] for row in masters.mappings if row[0]=='tidb' and row[3] in required}
    if not identifiers or not required<=mapped or any(not value.isdigit() for value in identifiers):raise CollectorError('historical_workshop_mapping_required')
    return masters,guard,sorted({int(value) for value in identifiers})


def refresh_motos(databases,connection,tidb_settings,start,end,*,reader_factory=historical_reader,attendance_reader_factory=AttendanceReader,prepared=None):
    masters,guard,branches=prepared or prepare_motos(databases,start,end)
    if mapping_version(databases,'motos')!=guard:raise CollectorError('historical_mapping_changed')
    attendance=attendance_reader_factory(connection)
    with reader_factory(tidb_settings,branches) as appointments:
        context=complete_context(start,end,lambda first,last:normalize_motos_appointments(appointments.read(first,last),masters),
            lambda first,last:attendance.presences('motos',first,last))
    return _publish(databases,'motos',context,start,end,guard)


def _publish(databases,unit,context,start,end,guard):
    checksum=hashlib.sha256((context.appointments.to_json(orient='records',date_format='iso')+context.presences.to_json(orient='records',date_format='iso')).encode()).hexdigest()
    version=json.dumps({'source_version':checksum,'mapping_version':guard,'appointment_range':[day.isoformat() for day in context.appointment_range],
        'presence_range':[day.isoformat() for day in context.presence_range]},sort_keys=True)
    result=EffectivenessService(databases).refresh(unit,context.appointments,context.presences,start,end,context_complete=True,input_version=version,observed_at=datetime.now(timezone.utc).isoformat(),
        source_appointments=context.source_appointments,source_presences=context.source_presences,
        source_ranges=([day.isoformat() for day in context.appointment_range],[day.isoformat() for day in context.presence_range]))
    return {**result,'context_rounds':context.rounds,'appointment_range':context.appointment_range,'presence_range':context.presence_range}

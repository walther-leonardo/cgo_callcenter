"""Period-context authority and deduplicated in-app historical change evidence."""
from datetime import date,datetime,time,timedelta
import json
from zoneinfo import ZoneInfo

LIMA=ZoneInfo('America/Lima')


def mature(payload,stamp):
    if not payload:return False
    day=date.fromisoformat(str(json.loads(payload)['fecha_cita'])[:10])
    cutoff=datetime.combine(day+timedelta(days=8),time.min,LIMA)
    observed=datetime.fromisoformat(stamp)
    if observed.tzinfo is None:raise ValueError('Change timestamp must be timezone-aware')
    return observed>=cutoff


def record_change(connection,identifier,before,after,stamp):
    connection.execute('INSERT INTO effectiveness_changes(appointment_id,before_json,after_json,observed_at,post_maturation) VALUES (?,?,?,?,?)',
        (identifier,before,after,stamp,int(mature(before or after,stamp))))


def invalidate(connection,start,end,stamp):
    previous=connection.execute('SELECT invalidated_at FROM effectiveness_reconciliations WHERE report_start=? AND report_end=?',(start,end)).fetchone()
    connection.execute('UPDATE effectiveness_contexts SET valid=0 WHERE report_start=? AND report_end=?',(start,end))
    connection.execute('UPDATE effectiveness_reconciliations SET invalidated_at=? WHERE report_start=? AND report_end=? AND invalidated_at IS NULL',(stamp,start,end))
    if previous and previous[0] is None:
        # No individual/financial push. The authenticated review interface reads this event.
        cutoff=datetime.combine(date.fromisoformat(end)+timedelta(days=7),time.min,LIMA)
        detail=json.dumps({'report_start':start,'report_end':end,'reason':'source_context_changed',
            'post_maturation':datetime.fromisoformat(stamp)>=cutoff})
        connection.execute("INSERT INTO business_events(action,subject,detail_json,occurred_at,confidential) VALUES ('effectiveness_context_stale',?,?,?,0)",
            (start+':'+end,detail,int(datetime.fromisoformat(stamp).timestamp())))


def invalidate_date(connection,day,current_period,stamp):
    periods=connection.execute('SELECT report_start,report_end FROM effectiveness_reconciliations WHERE report_start<=? AND report_end>?',(day,day)).fetchall()
    for period in periods:
        if tuple(period)!=tuple(current_period):invalidate(connection,*period,stamp)


def sync_contexts(connection,appointments_json,presences_json,current_period,stamp,source_ranges=None):
    """Invalidate cached graphs if shared/adjacent source nodes changed or disappeared."""
    new_a=json.loads(appointments_json);new_p=json.loads(presences_json)
    a_map={str(row['id_cita']):row for row in new_a};p_map={str(row['presencia_id']):row for row in new_p}
    def adjacent(appointment,presence):
        if appointment['placa_normalizada']!=presence['placa_normalizada']:return False
        delta=(date.fromisoformat(str(presence['fecha_visita'])[:10])-date.fromisoformat(str(appointment['fecha_cita'])[:10])).days
        return -4<=delta<=7
    contexts=connection.execute('SELECT report_start,report_end,appointments_json,presences_json FROM effectiveness_contexts WHERE valid=1').fetchall()
    for first,last,old_a_json,old_p_json in contexts:
        if (first,last)==tuple(current_period):continue
        old_a=json.loads(old_a_json);old_p=json.loads(old_p_json)
        old_a_map={str(row['id_cita']):row for row in old_a};old_p_map={str(row['presencia_id']):row for row in old_p}
        changed=any(a_map[key]!=value for key,value in old_a_map.items() if key in a_map) or any(p_map[key]!=value for key,value in old_p_map.items() if key in p_map)
        if source_ranges:
            (a_start,a_end),(p_start,p_end)=source_ranges
            changed=changed or any(a_start<=str(row['fecha_cita'])[:10]<a_end and key not in a_map for key,row in old_a_map.items())
            if p_start is not None:
                changed=changed or any(p_start<=str(row['fecha_visita'])[:10]<p_end and key not in p_map for key,row in old_p_map.items())
        if not changed:
            old_p_plates={row['placa_normalizada'] for row in old_p};old_a_plates={row['placa_normalizada'] for row in old_a}
            changed=any(row['placa_normalizada'] in old_p_plates and any(adjacent(row,p) for p in old_p) for key,row in a_map.items() if key not in old_a_map)
            changed=changed or any(row['placa_normalizada'] in old_a_plates and any(adjacent(a,row) for a in old_a) for key,row in p_map.items() if key not in old_p_map)
        if changed:invalidate(connection,first,last,stamp)

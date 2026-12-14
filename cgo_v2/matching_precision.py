"""D84 date-only creation ordering and explicit unresolved precision review."""
import pandas as pd
from matching_efectividad import es_preventivo,numero_cita


def ordering_inputs(citas):
    if not {'creation_date','creation_time_known'}<=set(citas.columns):return citas
    result=citas.copy();keys=[]
    for row in citas.to_dict('records'):
        actual=row.get('fecha_creacion_lima')
        if pd.notna(actual):keys.append(actual)
        elif row.get('creation_date'):
            # Ephemeral calendar ordering key, never stored/displayed as a source time.
            keys.append(pd.Timestamp(row['creation_date'],tz='America/Lima'))
        else:keys.append(pd.NaT)
    result['fecha_creacion_lima']=pd.to_datetime(keys,errors='coerce',utc=True)
    return result


def precision_review(matches,candidates,original):
    if not {'creation_date','creation_time_known'}<=set(original.columns):return set()
    metadata={str(row['id_cita']):row for row in original.to_dict('records')}
    groups={}
    for key,indices in candidates.groupby(['presencia_id','agente','nivel','distancia'],sort=False,dropna=False).groups.items():
        if len(indices)>1:groups[(str(key[0]),key[1],int(key[2]),int(key[3]))]=candidates.loc[indices]
    flagged=set()
    for match in matches.to_dict('records'):
        if match.get('criterio_matching')=='MANUAL':continue
        selected=str(match['id_cita'])
        group=groups.get((str(match['presencia_id']),match.get('persona_creditada'),int(match['nivel_efectividad']),abs(int(match['diferencia_dias']))))
        if group is None:continue
        if match['nivel_efectividad']==1:
            hours=pd.to_datetime(group.fecha_hora_cita_lima,errors='coerce',utc=True)
            if hours.notna().any():
                group=group.loc[hours.eq(hours.max())]
                if len(group)==1:continue
        if group.motivos.apply(es_preventivo).sum()==1:continue
        if selected not in set(group.id_cita.astype(str)):continue
        rows=[metadata[str(identifier)] for identifier in group.id_cita]
        selected_date=metadata[selected].get('creation_date')
        if not selected_date or any(not row.get('creation_date') for row in rows):
            flagged.add(selected);continue
        same_day=[row for row in rows if row.get('creation_date')==selected_date]
        def bounds(row):
            day=pd.Timestamp(row['creation_date'],tz='America/Lima')
            actual=row.get('fecha_creacion_lima')
            known=bool(row.get('creation_time_known')) and pd.notna(actual)
            lower=pd.Timestamp(actual) if known else day
            upper=lower if known else day+pd.Timedelta(days=1)-pd.Timedelta(nanoseconds=1)
            number=numero_cita(row['appointment_number'])
            return (lower.value,number),(upper.value,number),known
        selected_low,selected_high,selected_known=bounds(metadata[selected])
        for other in same_day:
            if str(other['id_cita'])==selected:continue
            low,high,known=bounds(other)
            if selected_known and known:continue
            if not (selected_high<low or high<selected_low):
                flagged.add(selected);break
    return flagged

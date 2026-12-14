from datetime import date,timedelta
import pandas as pd
import pytest

from cgo_v2.matching_context import complete_context
from cgo_v2.tidb import CollectorError
from matching_efectividad import calcular_matching_efectividad


def fixtures():
    appointments=[];presences=[]
    for number in range(-5,7):
        day=date(2026,11,1)+timedelta(days=number*6)
        appointments.append(dict(id_cita=str(number),appointment_number=number+20,placa_normalizada='CHAIN',fecha_cita=day,fecha_hora_cita_lima=pd.Timestamp(day)+pd.Timedelta(hours=9),fecha_creacion_lima=pd.Timestamp('2026-01-01'),agente='fixture',motivos='Preventivo'))
        presences.append(dict(presencia_id=f'p{number}',placa_normalizada='CHAIN',fecha_visita=day+timedelta(days=3),fuente='fixture'))
    return pd.DataFrame(appointments),pd.DataFrame(presences)


def reader(frame,column,calls):
    def read(first,last):
        calls.append((first,last))
        return frame.loc[frame[column].ge(first)&frame[column].lt(last)].copy()
    return read


def test_chained_context_extends_beyond_fixed_lookback_and_matches_global_partition():
    appointments,presences=fixtures();a_calls,p_calls=[],[]
    first,last=date(2026,11,1),date(2026,11,7)
    context=complete_context(first,last,reader(appointments,'fecha_cita',a_calls),reader(presences,'fecha_visita',p_calls))
    assert context.rounds>2 and context.appointment_range[0]<first-timedelta(days=7)
    assert context.appointment_range[1]>last+timedelta(days=7)
    global_matches=calcular_matching_efectividad(appointments,presences)
    partition=calcular_matching_efectividad(context.appointments,context.presences)
    wanted=set(appointments.loc[appointments.fecha_cita.ge(first)&appointments.fecha_cita.lt(last),'id_cita'])
    columns=['id_cita','presencia_id','nivel_efectividad']
    pd.testing.assert_frame_equal(global_matches.loc[global_matches.id_cita.isin(wanted),columns].reset_index(drop=True),partition.loc[partition.id_cita.isin(wanted),columns].reset_index(drop=True))
    for calls in (a_calls,p_calls):
        assert all(0<(end-start).days<=31 for start,end in calls)
        for index,(start,end) in enumerate(calls):
            assert all(end<=other_start or other_end<=start for other_start,other_end in calls[:index])


def test_unclosed_or_failed_context_never_claims_complete():
    appointments,presences=fixtures()
    with pytest.raises(CollectorError,match='unclosed'):
        complete_context(date(2026,11,1),date(2026,11,7),reader(appointments,'fecha_cita',[]),reader(presences,'fecha_visita',[]),max_rounds=1)
    def failing(*_): raise CollectorError('timeout',True)
    with pytest.raises(CollectorError,match='timeout'):
        complete_context(date(2026,11,1),date(2026,11,7),reader(appointments,'fecha_cita',[]),failing)


def test_empty_verified_sources_and_missing_out_of_range_rows():
    appointments,presences=fixtures()
    context=complete_context(date(2026,11,1),date(2026,11,7),lambda *_:appointments.iloc[:0],lambda *_:presences.iloc[:0])
    assert context.appointments.empty and context.presences.empty
    with pytest.raises(CollectorError,match='range_contract'):
        complete_context(date(2026,11,1),date(2026,11,7),lambda *_:appointments,lambda *_:presences)

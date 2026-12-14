"""Prove matching-component closure before publishing a partitioned historical refresh.

A fixed seven-day lookback is insufficient for chained one-to-one conflicts. Readers
must return complete bounded half-open date ranges or raise; this module never connects.
"""
from dataclasses import dataclass
from datetime import date,timedelta

import pandas as pd
from matching_efectividad import construir_candidatos
from .tidb import CollectorError


@dataclass(frozen=True)
class MatchingContext:
    appointments: pd.DataFrame
    presences: pd.DataFrame
    appointment_range: tuple
    presence_range: tuple
    rounds: int
    source_appointments: pd.DataFrame | None = None
    source_presences: pd.DataFrame | None = None


class _Ranges:
    def __init__(self,reader,identity):
        self.reader,self.identity=reader,identity
        self.start=self.end=None
        self.frames=[]

    def ensure(self,start,end):
        ranges=[(start,end)] if self.start is None else ([(start,self.start)] if start<self.start else [])+([(self.end,end)] if end>self.end else [])
        for first,last in ranges:
            while first<last:
                stop=min(last,first+timedelta(days=31))
                frame=self.reader(first,stop)
                if self.identity not in frame:
                    raise CollectorError('matching_context_contract')
                self.frames.append(frame.copy())
                first=stop
        self.start=min(start,self.start) if self.start else start
        self.end=max(end,self.end) if self.end else end

    def frame(self):
        frame=pd.concat(self.frames,ignore_index=True)
        if frame[self.identity].astype(str).duplicated().any():
            # Disjoint range reads cannot legitimately repeat an identity. A moved
            # source row must be retried, not silently deduplicated into a mixed view.
            raise CollectorError('matching_context_source_changed',True)
        return frame


def complete_context(start,end,appointment_reader,presence_reader,*,max_days=400,max_rounds=64,max_rows=100000):
    if (type(start) is not date or type(end) is not date or not 0<(end-start).days<=31
        or not 31<=max_days<=800 or not 1<=max_rounds<=128 or not 1<=max_rows<=200000):
        raise CollectorError('matching_context_bounds')
    appointments=_Ranges(appointment_reader,'id_cita')
    presences=_Ranges(presence_reader,'presencia_id')
    a_start,a_end=start,end
    p_start,p_end=start-timedelta(days=4),end+timedelta(days=7)
    for round_number in range(1,max_rounds+1):
        if max((a_end-a_start).days,(p_end-p_start).days)>max_days:
            raise CollectorError('matching_context_unclosed')
        appointments.ensure(a_start,a_end);presences.ensure(p_start,p_end)
        citas,present=appointments.frame(),presences.frame()
        if len(citas)+len(present)>max_rows:
            raise CollectorError('matching_context_row_bound')
        scheduled=pd.to_datetime(citas.fecha_cita,errors='coerce').dt.date
        visits=pd.to_datetime(present.fecha_visita,errors='coerce').dt.date
        if scheduled.isna().any() or visits.isna().any():
            raise CollectorError('matching_context_dates')
        if not scheduled.map(lambda day:a_start<=day<a_end).all() or not visits.map(lambda day:p_start<=day<p_end).all():
            raise CollectorError('matching_context_range_contract')
        edges=construir_candidatos(citas,present)
        graph={}
        for appointment,presence in edges[['id_cita','presencia_id']].itertuples(index=False,name=None):
            a,p=('a',str(appointment)),('p',str(presence))
            graph.setdefault(a,set()).add(p);graph.setdefault(p,set()).add(a)
        reached={('a',str(identifier)) for identifier in citas.loc[scheduled.ge(start)&scheduled.lt(end),'id_cita']}
        pending=list(reached)
        while pending:
            for other in graph.get(pending.pop(),()):
                if other not in reached:
                    reached.add(other);pending.append(other)
        chosen_a=citas.id_cita.astype(str).isin({identifier for kind,identifier in reached if kind=='a'})
        chosen_p=present.presencia_id.astype(str).isin({identifier for kind,identifier in reached if kind=='p'})
        next_a_start,next_a_end=a_start,a_end
        next_p_start,next_p_end=p_start,p_end
        if chosen_p.any():
            next_a_start=min(a_start,visits[chosen_p].min()-timedelta(days=7))
            next_a_end=max(a_end,visits[chosen_p].max()+timedelta(days=5))
        if chosen_a.any():
            next_p_start=min(p_start,scheduled[chosen_a].min()-timedelta(days=4))
            next_p_end=max(p_end,scheduled[chosen_a].max()+timedelta(days=8))
        if (next_a_start,next_a_end,next_p_start,next_p_end)==(a_start,a_end,p_start,p_end):
            return MatchingContext(citas.loc[chosen_a].copy(),present.loc[chosen_p].copy(),(a_start,a_end),(p_start,p_end),round_number,citas,present)
        a_start,a_end,p_start,p_end=next_a_start,next_a_end,next_p_start,next_p_end
    raise CollectorError('matching_context_unclosed')

"""D40/D42 versioned workshop capacity; suggestions never approve target changes."""
from datetime import date
from fractions import Fraction
import time
import json
import hashlib

from .auth import AccessError,audit
from .masters import iso_date
from .permissions import allowed
from .targets import decimal_text,capacity_suggestion


class CapacityService:
    def __init__(self,databases,clock=time.time):self.databases,self.clock=databases,clock

    def _require(self,connection,actor,workshop):
        row=connection.execute('SELECT unit FROM workshops WHERE id=?',(workshop,)).fetchone()
        if not row:raise AccessError(404,'Taller no encontrado')
        if not allowed(actor,'business_rules',row[0]):raise AccessError(403,'Acceso denegado')
        return row[0]

    @staticmethod
    def _capacity(value):
        if value is not None and (type(value) is not int or not 0<=value<=100000):raise AccessError(422,'Capacidad debe ser un entero no negativo o sin definir')

    def configure(self,actor,workshop,effective_from,weekday_capacity,saturday_capacity,reason):
        iso_date(effective_from);self._capacity(weekday_capacity);self._capacity(saturday_capacity)
        if not reason.strip():raise AccessError(422,'Motivo requerido')
        with self.databases.connect('config') as connection:
            unit=self._require(connection,actor,workshop)
            before=connection.execute('SELECT id,weekday_capacity,saturday_capacity FROM workshop_capacities WHERE workshop_id=? AND effective_from<=? ORDER BY effective_from DESC,id DESC LIMIT 1',(workshop,effective_from)).fetchone()
            cursor=connection.execute('INSERT INTO workshop_capacities(workshop_id,effective_from,weekday_capacity,saturday_capacity,reason,actor_user_id,created_at) VALUES (?,?,?,?,?,?,?)',
                (workshop,effective_from,weekday_capacity,saturday_capacity,reason.strip(),actor.user_id,int(self.clock())))
            audit(connection,int(self.clock()),actor.user_id,'workshop_capacity_version',f'{unit}:{workshop}',before=list(before) if before else None,
                after={'version':cursor.lastrowid,'effective_from':effective_from,'weekday_capacity':weekday_capacity,'saturday_capacity':saturday_capacity,'reason':reason.strip()})
            connection.commit();return cursor.lastrowid

    def limit(self,actor,workshop,on_date,capacity,reason):
        iso_date(on_date);self._capacity(capacity)
        if not reason.strip():raise AccessError(422,'Motivo requerido')
        with self.databases.connect('config') as connection:
            unit=self._require(connection,actor,workshop)
            previous=connection.execute('SELECT id,capacity FROM workshop_date_caps WHERE workshop_id=? AND on_date=? ORDER BY id DESC LIMIT 1',(workshop,on_date)).fetchone()
            cursor=connection.execute('INSERT INTO workshop_date_caps(workshop_id,on_date,capacity,reason,actor_user_id,created_at) VALUES (?,?,?,?,?,?)',(workshop,on_date,capacity,reason.strip(),actor.user_id,int(self.clock())))
            audit(connection,int(self.clock()),actor.user_id,'workshop_date_cap',f'{unit}:{workshop}:{on_date}',before=list(previous) if previous else None,
                after={'version':cursor.lastrowid,'capacity':capacity,'reason':reason.strip()})
            connection.commit();return cursor.lastrowid

    def suggestion(self,unit,on_date):
        if unit not in {'autos','motos'}:raise AccessError(422,'Unidad inválida')
        day=iso_date(on_date)
        rows=[];normal=[];restricted=[]
        with self.databases.connect('config') as connection:
            for workshop,name in connection.execute('SELECT id,display_name FROM workshops WHERE unit=? ORDER BY id',(unit,)):
                base=connection.execute('SELECT id,weekday_capacity,saturday_capacity FROM workshop_capacities WHERE workshop_id=? AND effective_from<=? ORDER BY effective_from DESC,id DESC LIMIT 1',(workshop,day)).fetchone()
                override=connection.execute('SELECT id,capacity FROM workshop_date_caps WHERE workshop_id=? AND on_date=? ORDER BY id DESC LIMIT 1',(workshop,day)).fetchone()
                weekday=date.fromisoformat(day).weekday()
                standard=(0 if weekday==6 else base[2] if weekday==5 else base[1]) if base else None
                limited=override[1] if override and override[1] is not None else standard
                rows.append({'workshop_id':workshop,'name':name,'normal':standard,'restricted':limited,'capacity_version':base[0] if base else None,'cap_version':override[0] if override else None})
                normal.append(standard);restricted.append(limited)
        try:suggestion=capacity_suggestion(normal,restricted)
        except AccessError:suggestion=None # An increased/uncertain reference requires manual review.
        version=hashlib.sha256(json.dumps([unit,day,rows],sort_keys=True).encode()).hexdigest()
        return {'unit':unit,'date':day,'workshops':rows,'version':version,'suggested_fraction':decimal_text(suggestion) if suggestion is not None else None,
            'suggested_fraction_exact':[suggestion.numerator,suggestion.denominator] if suggestion is not None else None,'requires_approval':True}

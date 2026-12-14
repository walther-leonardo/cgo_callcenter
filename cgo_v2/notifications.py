"""Predefined opt-in Web Push catalog. Payloads never accept individual/financial text."""
import base64
from datetime import datetime,timedelta
import hashlib
import json
import re
import time
from urllib.parse import urlsplit

from .auth import AccessError,audit
from .permissions import Principal,allowed
from .scheduling import LIMA
from .locking import instance_lock


def endpoint_valid(endpoint):
    try:
        url = urlsplit(endpoint)
        host = (url.hostname or "").lower()
        return (url.scheme=="https" and url.port in {None,443} and not url.username and not url.password and not url.fragment
            and len(endpoint)<=4096 and bool(url.path) and (host in {"fcm.googleapis.com","updates.push.services.mozilla.com","web.push.apple.com"} or host.endswith(".notify.windows.com")))
    except ValueError:
        return False


def valid_key(value,length):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,200}={0,2}",value):
        return False
    try: return len(base64.urlsafe_b64decode(value+"="*((-len(value))%4)))==length
    except ValueError: return False


class NotificationService:
    def __init__(self,databases,clock=lambda:datetime.now(LIMA),sleep=time.sleep,retries=3,delay_seconds=5):
        self.databases,self.clock,self.sleep = databases,clock,sleep
        self.retries,self.delay_seconds = retries,delay_seconds

    def _recipient(self,connection,user_id,unit):
        row = connection.execute("SELECT role,agent_id,active FROM users WHERE id=?",(user_id,)).fetchone()
        if not row or not row[2]: return None
        units = frozenset(r[0] for r in connection.execute("SELECT unit FROM user_units WHERE user_id=?",(user_id,)))
        principal = Principal(user_id,row[0],units,row[1])
        return principal if allowed(principal,"aggregate",unit) else None

    def subscribe(self,actor,unit,endpoint,p256dh,auth):
        if not allowed(actor,"aggregate",unit): raise AccessError(403,"Acceso denegado")
        if not endpoint_valid(endpoint) or not valid_key(p256dh,65) or not valid_key(auth,16):
            raise AccessError(422,"Suscripción no válida")
        with self.databases.connect("config") as connection:
            connection.execute("BEGIN IMMEDIATE")
            # Browser account switching cannot retain another account's subscriptions.
            connection.execute("DELETE FROM push_subscriptions WHERE endpoint=? AND user_id<>?",(endpoint,actor.user_id))
            connection.execute("INSERT INTO push_subscriptions(user_id,unit,endpoint,p256dh,auth) VALUES (?,?,?,?,?) ON CONFLICT(user_id,unit,endpoint) DO UPDATE SET p256dh=excluded.p256dh,auth=excluded.auth",
                (actor.user_id,unit,endpoint,p256dh,auth))
            connection.commit()

    def unsubscribe(self,actor,endpoint):
        with self.databases.connect("config") as connection:
            connection.execute("DELETE FROM push_subscriptions WHERE user_id=? AND endpoint=?",(actor.user_id,endpoint))
            connection.commit()

    def configuration(self,actor,unit):
        if not allowed(actor,'notifications',unit):raise AccessError(403,'Acceso denegado')
        with self.databases.connect('config') as connection:
            recipients=[]
            for identifier,name,role in connection.execute('SELECT id,username,role FROM users WHERE active=1 ORDER BY username'):
                if self._recipient(connection,identifier,unit):
                    devices=connection.execute('SELECT count(*) FROM push_subscriptions WHERE user_id=? AND unit=?',(identifier,unit)).fetchone()[0]
                    recipients.append(dict(id=identifier,username=name,role=role,opted_in_devices=devices))
            ids={row['id'] for row in recipients}
            rules=[dict(user_id=row[0],event=row[1],enabled=bool(row[2]),weekday_times=json.loads(row[3]),saturday_times=json.loads(row[4]))
                for row in connection.execute('SELECT user_id,event,enabled,weekday_times_json,saturday_times_json FROM notification_rules WHERE unit=? ORDER BY user_id,event',(unit,))
                if row[0] in ids and (row[1]=='operational_summary' or actor.role=='superadmin')]
        return {'recipients':recipients,'rules':rules}

    def configure(self,actor,unit,user_id,event,enabled,weekday_times=None,saturday_times=None):
        if not allowed(actor,"notifications",unit): raise AccessError(403,"Acceso denegado")
        if event not in {"operational_summary","technical_alert"} or type(enabled) is not bool:
            raise AccessError(422,"Evento inválido")
        weekday_times = weekday_times if weekday_times is not None else ["12:00","19:05"]
        saturday_times = saturday_times if saturday_times is not None else ["13:05"]
        if any(not isinstance(times,list) or len(times)>12 or any(not isinstance(t,str) or not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]",t) for t in times) for times in (weekday_times,saturday_times)):
            raise AccessError(422,"Horario de notificación inválido")
        with self.databases.connect("config") as connection:
            recipient = self._recipient(connection,user_id,unit)
            if not recipient or (event=="technical_alert" and (actor.role!="superadmin" or recipient.role!="superadmin")):
                raise AccessError(403,"Destinatario no autorizado")
            old = connection.execute("SELECT enabled,weekday_times_json,saturday_times_json FROM notification_rules WHERE user_id=? AND unit=? AND event=?",(user_id,unit,event)).fetchone()
            before = {"enabled":bool(old[0]),"weekday_times":json.loads(old[1]),"saturday_times":json.loads(old[2])} if old else None
            after = {"enabled":enabled,"weekday_times":sorted(set(weekday_times)),"saturday_times":sorted(set(saturday_times))}
            connection.execute("INSERT INTO notification_rules VALUES (?,?,?,?,?,?,?) ON CONFLICT(user_id,unit,event) DO UPDATE SET enabled=excluded.enabled,weekday_times_json=excluded.weekday_times_json,saturday_times_json=excluded.saturday_times_json,updated_by=excluded.updated_by",
                (user_id,unit,event,int(enabled),json.dumps(sorted(set(weekday_times))),json.dumps(sorted(set(saturday_times))),actor.user_id))
            audit(connection,int(self.clock().timestamp()),actor.user_id,"notification_rule",f"{unit}:{user_id}:{event}",before=before,after=after)
            connection.commit()

    def queue_summary(self,unit,summary,now=None,holidays=frozenset()):
        now = (now or self.clock()).astimezone(LIMA)
        if now.weekday()==6 or now.date().isoformat() in holidays or summary is None:
            return 0
        buckets = summary.get("agenda_buckets",{})
        counts = {"agenda":summary.get("agenda_actual"),"hoy":buckets.get("HOY"),"manana":buckets.get("MANANA"),"futuro":buckets.get("PASADO_MANANA_O_MAS")}
        if any(type(value) is not int or value<0 for value in counts.values()):
            raise AccessError(422,"Resumen agregado inválido")
        slot = now.replace(second=0,microsecond=0).isoformat()
        with self.databases.connect("config") as connection:
            rows = connection.execute("SELECT s.id,s.user_id,r.weekday_times_json,r.saturday_times_json FROM push_subscriptions s JOIN notification_rules r ON r.user_id=s.user_id AND r.unit=s.unit WHERE s.unit=? AND r.event='operational_summary' AND r.enabled=1",(unit,)).fetchall()
            recipients = [(row[0],row[1]) for row in rows if self._recipient(connection,row[1],unit) and now.strftime("%H:%M") in json.loads(row[3] if now.weekday()==5 else row[2])]
        inserted = 0
        with self.databases.connect(unit) as connection:
            for subscription_id,user_id in recipients:
                tag = hashlib.sha256(f"{unit}:{user_id}:operational_summary:{slot}".encode()).hexdigest()[:32]
                payload = dict(event="operational_summary",unit=unit,counts=counts,tag=tag)
                cursor = connection.execute("INSERT OR IGNORE INTO notification_outbox(user_id,subscription_id,event,slot,payload_json) VALUES (?,?,'operational_summary',?,?)",
                    (user_id,subscription_id,slot,json.dumps(payload)))
                inserted += cursor.rowcount
            connection.commit()
        return inserted

    def deliver(self,unit,sender):
        """Sender receives only an allowlisted provider endpoint and fixed aggregate payload."""
        if unit not in {"autos","motos"}: raise AccessError(422,"Unidad inválida")
        with instance_lock(self.databases.root / "job_locks" / f"push_{unit}",timeout=0):
            return self._deliver(unit,sender)

    def _deliver(self,unit,sender):
        outcomes = {"sent":0,"failed":0,"skipped":0}
        with self.databases.connect(unit) as connection:
            queued = connection.execute("SELECT id,user_id,subscription_id,event,slot,payload_json FROM notification_outbox WHERE state='pending' ORDER BY id LIMIT 20").fetchall()
        for identifier,user_id,subscription_id,event,slot,payload in queued:
            with self.databases.connect("config") as config:
                row = config.execute("SELECT endpoint,p256dh,auth FROM push_subscriptions WHERE id=? AND user_id=? AND unit=?",(subscription_id,user_id,unit)).fetchone()
                recipient = self._recipient(config,user_id,unit)
                enabled = config.execute("SELECT enabled FROM notification_rules WHERE user_id=? AND unit=? AND event=?",(user_id,unit,event)).fetchone()
            created = json.loads(payload).get("created_at",slot)
            expired = self.clock()-datetime.fromisoformat(created)>timedelta(days=1)
            state,error,attempts = "skipped",None,0
            if row and recipient and (event!="technical_alert" or recipient.role=="superadmin") and enabled and enabled[0] and not expired and endpoint_valid(row[0]):
                for attempt in range(self.retries+1):
                    attempts += 1
                    try:
                        sender({"endpoint":row[0],"keys":{"p256dh":row[1],"auth":row[2]}},json.loads(payload))
                        state = "sent"; break
                    except Exception as failure:
                        if getattr(failure,"status_code",None)==410:
                            # Provider confirmed expiration. Never remove a concurrently renewed key.
                            with self.databases.connect("config") as config:
                                config.execute("DELETE FROM push_subscriptions WHERE id=? AND user_id=? AND unit=? AND endpoint=? AND p256dh=? AND auth=?",
                                    (subscription_id,user_id,unit,*row))
                                config.commit()
                            state,error = "skipped","push_subscription_expired"; break
                        if getattr(failure,"recoverable",False) and attempt<self.retries:
                            self.sleep(self.delay_seconds); continue
                        state,error = "failed","push_delivery_failed"; break
            with self.databases.connect(unit) as connection:
                connection.execute("UPDATE notification_outbox SET state=?,error_code=?,attempts=attempts+? WHERE id=? AND state='pending'",(state,error,attempts,identifier))
                connection.commit()
            outcomes[state] += 1
        return outcomes

    def queue_technical(self,unit,episode):
        if unit not in {"autos","motos"}: raise AccessError(422,"Unidad inválida")
        with self.databases.connect("config") as config:
            subscriptions = config.execute("SELECT s.id,s.user_id FROM push_subscriptions s JOIN notification_rules r ON r.user_id=s.user_id AND r.unit=s.unit WHERE s.unit=? AND r.event='technical_alert' AND r.enabled=1",(unit,)).fetchall()
            recipients = []
            for subscription,user in subscriptions:
                principal = self._recipient(config,user,unit)
                if principal and principal.role=="superadmin": recipients.append((subscription,user))
        now = self.clock().isoformat()
        with self.databases.connect(unit) as connection:
            for subscription,user in recipients:
                tag = hashlib.sha256(f"{unit}:{user}:technical:{episode}".encode()).hexdigest()[:32]
                connection.execute("INSERT OR IGNORE INTO notification_outbox(user_id,subscription_id,event,slot,payload_json) VALUES (?,?,'technical_alert',?,?)",
                    (user,subscription,str(episode),json.dumps({"event":"technical_alert","unit":unit,"tag":tag,"created_at":now})))
            connection.commit()

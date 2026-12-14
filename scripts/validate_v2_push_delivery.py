"""Owner-authorized fixed technical push to one explicitly opted-in Superadmin only."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from cgo_v2.storage import DatabaseSet
from cgo_v2.notifications import NotificationService
from cgo_v2.push_delivery import PushSettings,PushSender

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--instance',required=True,type=Path);parser.add_argument('--config',required=True,type=Path);parser.add_argument('--recipient-id',required=True,type=int);parser.add_argument('--diagnostic',action='store_true');parser.add_argument('--retry-failed',action='store_true');args=parser.parse_args()
    db=DatabaseSet(args.instance)
    with db.connect('config') as connection:
        recipients=connection.execute("SELECT DISTINCT r.user_id FROM notification_rules r JOIN users u ON u.id=r.user_id JOIN push_subscriptions s ON s.user_id=r.user_id AND s.unit=r.unit WHERE r.unit='autos' AND r.event='technical_alert' AND r.enabled=1 AND u.role='superadmin' AND u.active=1").fetchall()
    if recipients!=[(args.recipient_id,)]:raise RuntimeError('Exactly the explicitly requested opted-in recipient must be enabled')
    with db.connect('autos') as connection:
        if connection.execute("SELECT 1 FROM notification_outbox WHERE state='pending' AND user_id<>?",(args.recipient_id,)).fetchone():raise RuntimeError('Unrelated pending delivery; test refused')
    sender=PushSender(PushSettings.from_file(args.config));diagnostics=[]
    service=NotificationService(db)
    episode='owner-authorized-desktop-validation-'+('diagnostic-v2' if args.diagnostic else 'v1')
    with db.connect('autos') as connection:
        if connection.execute("SELECT 1 FROM notification_outbox WHERE state='pending' AND (user_id<>? OR event<>'technical_alert' OR slot<>?)",(args.recipient_id,episode)).fetchone():raise RuntimeError('Unrelated pending delivery; test refused')
    service.queue_technical('autos',episode)
    if args.retry_failed:
        with db.connect('autos') as connection:
            connection.execute("UPDATE notification_outbox SET state='pending',error_code=NULL WHERE user_id=? AND event='technical_alert' AND slot=? AND state='failed'",(args.recipient_id,episode));connection.commit()
    def send(subscription,payload):
        try:return sender(subscription,payload)
        except Exception as error:
            diagnostics.append({'error_type':type(error).__name__,'http_status':getattr(error,'status_code',None)});raise
    result=service.deliver('autos',send)
    print(json.dumps({'scope':'Fixed technical test; requested Superadmin device only','provider_delivery':result,'diagnostics':diagnostics}))
    if result['failed'] or result['sent']<1:raise SystemExit(2)

if __name__=='__main__':main()

from datetime import datetime
import json
import pytest

from cgo_v2.storage import DatabaseSet
from cgo_v2.worker import backup_daily
from cgo_v2.scheduling import LIMA


def test_sibling_instances_backup_retention_and_restore_are_isolated(tmp_path):
    one,two=DatabaseSet(tmp_path/'one'),DatabaseSet(tmp_path/'two')
    for db,label in ((one,'First fixture'),(two,'Second fixture')):
        db.initialize()
        with db.connect('config') as c:
            c.execute("INSERT INTO agents(display_name,primary_unit) VALUES (?,'autos')",(label,));c.commit()
        backup_daily(db,datetime(2026,12,1,2,tzinfo=LIMA))
    first=one.backup_root/'daily-2026-12-01'
    second=two.backup_root/'daily-2026-12-01'
    assert first!=second and first.is_dir() and second.is_dir()
    assert json.loads((first/'manifest.json').read_text())['instance_id']!=json.loads((second/'manifest.json').read_text())['instance_id']
    with pytest.raises(ValueError,match='ownership'):two.restore(first)
    with two.connect('config') as c:assert c.execute('SELECT display_name FROM agents').fetchone()[0]=='Second fixture'
    two.restore(second)
    backup_daily(one,datetime(2026,12,9,2,tzinfo=LIMA))
    assert not first.exists() and second.is_dir()
    assert len(list(two.backup_root.glob('pre-restore-*')))==1


def test_unowned_legacy_backup_is_preserved_and_not_silently_restored(tmp_path):
    db=DatabaseSet(tmp_path/'instance');db.initialize()
    backup_daily(db,datetime(2026,12,1,2,tzinfo=LIMA))
    legacy=db.backup_root/'daily-2026-12-01';manifest=legacy/'manifest.json'
    payload=json.loads(manifest.read_text());payload.pop('instance_id');manifest.write_text(json.dumps(payload))
    with pytest.raises(ValueError,match='ownership'):db.restore(legacy)
    backup_daily(db,datetime(2026,12,9,2,tzinfo=LIMA))
    assert legacy.is_dir()

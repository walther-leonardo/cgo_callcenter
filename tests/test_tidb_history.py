from datetime import date
import pytest
from cgo_v2.tidb import CollectorError
from cgo_v2.tidb_history import historical_reader
from test_tidb import FakeConnection,settings,row,factory


class WindowSource(FakeConnection):
    def execute(self,query,parameters=None):
        if query.startswith('SELECT ') and 'FROM appointments' in query:
            self.sql.append((query,parameters));self.page+=1
            if self.failure_page==self.page:raise CollectorError('timeout',True)
            start,end,after,limit=parameters[-4:]
            self.result=[r for r in self.records if start<=r['scheduled_date']<end and r['id']>after][:limit]
        else:super().execute(query,parameters)


def test_historical_reads_share_one_snapshot_and_never_persist_operational_cache(tmp_path):
    records=[row(1),row(2)];records[0]['scheduled_date']=date(2026,11,30);records[1]['scheduled_date']=date(2026,12,1)
    source=WindowSource(records)
    with historical_reader(settings(tmp_path),[1],connection_factory=factory(source)) as reader:
        assert [r['id'] for r in reader.read(date(2026,11,1),date(2026,12,1))]==[1]
        assert [r['id'] for r in reader.read(date(2026,12,1),date(2027,1,1))]==[2]
    assert source.rolled_back and sum(query=='START TRANSACTION' for query,_ in source.sql)==1
    assert sum(query.startswith('EXPLAIN ') for query,_ in source.sql)==1
    assert all(not query.startswith(('INSERT','UPDATE','DELETE','ALTER','CREATE','GRANT')) for query,_ in source.sql)
    assert not list(tmp_path.glob('*.db'))


def test_historical_failure_rolls_back_and_rejects_duplicate_range_or_unbounded_reads(tmp_path):
    source=WindowSource([row(1)])
    with pytest.raises(CollectorError,match='source_contract'):
        with historical_reader(settings(tmp_path),[1],connection_factory=factory(source)) as reader:
            reader.read(date(2026,12,1),date(2027,1,1))
            reader.read(date(2026,12,1),date(2027,1,1))
    assert source.rolled_back
    with historical_reader(settings(tmp_path),[1],connection_factory=factory(WindowSource([]))) as reader:
        with pytest.raises(CollectorError):reader.read(date(2026,1,1),date(2027,1,1))

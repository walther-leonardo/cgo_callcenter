import pytest
from cgo_v2.databricks_session import DatabricksSettings,oauth_connection
from cgo_v2.tidb import CollectorError


def test_endpoint_only_config_never_parses_or_interpolates_other_credentials(tmp_path,monkeypatch):
    monkeypatch.setenv('PRIVATE_TEST_VALUE','must-not-load')
    path=tmp_path/'source.env'
    path.write_text('DATABRICKS_SERVER_HOSTNAME=fixture.cloud.databricks.com\nDATABRICKS_HTTP_PATH=/sql/1.0/warehouses/fixture\nJWT_SECRET_KEY="unterminated-secret\nTIDB_PASSWORD=${PRIVATE_TEST_VALUE}\n')
    settings=DatabricksSettings.from_file(path)
    assert settings.hostname=='fixture.cloud.databricks.com' and 'must-not-load' not in repr(settings)


def test_oauth_is_explicit_memory_only_and_connection_closes_without_leaking_details(capsys):
    calls=[]
    class Connection:
        closed=False
        def close(self):self.closed=True;print('private-close-detail')
    connection=Connection()
    def factory(**kwargs):calls.append(kwargs);print('private-oauth-detail');return connection
    with oauth_connection(DatabricksSettings('fixture.cloud.databricks.com','/sql/fixture'),factory=factory) as active:
        assert active is connection
    assert connection.closed and calls[0]['auth_type']=='databricks-oauth' and calls[0]['oauth_token_cache_enabled'] is False
    assert capsys.readouterr().out==''
    def failing(**_):raise RuntimeError('private-token')
    with pytest.raises(CollectorError,match='databricks_authentication'):
        with oauth_connection(DatabricksSettings('fixture.cloud.databricks.com','/sql/fixture'),factory=failing):pass

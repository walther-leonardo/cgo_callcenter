"""Host OAuth connection with endpoint-only configuration and memory-only tokens."""
from contextlib import contextmanager,redirect_stdout,redirect_stderr
from dataclasses import dataclass
from io import StringIO
import logging
from pathlib import Path
import re

from .tidb import CollectorError


@dataclass(frozen=True)
class DatabricksSettings:
    hostname: str
    http_path: str

    @classmethod
    def from_file(cls,path):
        from dotenv import dotenv_values
        keys={'DATABRICKS_SERVER_HOSTNAME','DATABRICKS_HTTP_PATH'};selected=[]
        with Path(path).open(encoding='utf-8-sig') as source:
            for line in source:
                match=re.match(r'\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=',line)
                if match and match[1] in keys:selected.append(line)
        values=dotenv_values(stream=StringIO(''.join(selected)),interpolate=False)
        host,path=values.get('DATABRICKS_SERVER_HOSTNAME') or '',values.get('DATABRICKS_HTTP_PATH') or ''
        if (not re.fullmatch(r'[A-Za-z0-9.-]{1,253}',host) or not path.startswith('/sql/') or len(path)>500
            or any(character in path for character in ('\r','\n','?','#'))):
            raise CollectorError('databricks_endpoint_configuration')
        return cls(host,path)


@contextmanager
def oauth_connection(settings,*,factory=None):
    if factory is None:
        from databricks import sql
        factory=sql.connect
    loggers=[logging.getLogger(name) for name in ('databricks','databricks.sql','databricks.sdk')]
    levels=[logger.level for logger in loggers]
    for logger in loggers:logger.setLevel(logging.CRITICAL)
    connection=None
    try:
        try:
            # Browser SSO may reuse the existing sign-in; OAuth details do not enter logs.
            with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
                connection=factory(server_hostname=settings.hostname,http_path=settings.http_path,auth_type='databricks-oauth',
                    _socket_timeout=30,_retry_stop_after_attempts_count=1,oauth_token_cache_enabled=False)
        except Exception:raise CollectorError('databricks_authentication') from None
        yield connection
    finally:
        try:
            if connection is not None:
                try:
                    with redirect_stdout(StringIO()),redirect_stderr(StringIO()):connection.close()
                except Exception:raise CollectorError('databricks_connection',True) from None
        finally:
            for logger,level in zip(loggers,levels):logger.setLevel(level)

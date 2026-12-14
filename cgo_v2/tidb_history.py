"""One consistent read-only TiDB transaction for historical matching context.

No operational snapshot/status writes, source mutations, arbitrary SQL or write probes.
"""
from contextlib import contextmanager
from datetime import date

from .tidb import (SOURCE_FIELDS,TLS_QUERY,GRANTS_QUERY,COLUMNS_QUERY,ReadCursor,
    CollectorError,bounded_query,verify_grants,connect_source)


class HistoricalReader:
    def __init__(self,cursor,branches,page_size,max_rows):
        self.cursor,self.branches,self.page_size,self.max_rows=cursor,branches,page_size,max_rows
        self.seen=set();self.plan_verified=False

    def read(self,start,end):
        query,parameters=bounded_query(self.branches,start,end,0,self.page_size)
        if not self.plan_verified:
            self.cursor.execute('EXPLAIN '+query,parameters)
            if not self.cursor.fetchall():raise CollectorError('query_plan_unavailable')
            self.plan_verified=True
        result=[];after=0
        while True:
            query,parameters=bounded_query(self.branches,start,end,after,self.page_size)
            self.cursor.execute(query,parameters);page=self.cursor.fetchall()
            if not page:break
            if len(page)>self.page_size:raise CollectorError('pagination_contract')
            for row in page:
                if (not set(SOURCE_FIELDS)<=row.keys() or type(row['id']) is not int or row['id']<=after or row['id'] in self.seen
                    or row['branch_id'] not in self.branches or row['status'] not in {'scheduled','cancelled','rescheduled'}
                    or row.get('branch_timezone')!='America/Lima' or not start<=row['scheduled_date']<end):
                    raise CollectorError('source_contract')
                self.seen.add(row['id']);after=row['id'];result.append(row)
                if len(self.seen)>self.max_rows:raise CollectorError('row_bound_exceeded')
            if len(page)<self.page_size:break
        return result


@contextmanager
def historical_reader(settings,branches,*,connection_factory=connect_source,page_size=500,max_rows=100000):
    settings.validate()
    query,_=bounded_query(branches,date(2026,1,1),date(2026,1,2),0,page_size)
    if type(max_rows) is not int or not 1<=max_rows<=100000:raise CollectorError('invalid_collection_bounds')
    permitted={TLS_QUERY,GRANTS_QUERY,COLUMNS_QUERY,query,'EXPLAIN '+query,'START TRANSACTION'}
    with connection_factory(settings) as connection:
        with connection.cursor() as raw:
            cursor=ReadCursor(raw,permitted)
            cursor.execute(TLS_QUERY);cipher=cursor.fetchone()
            if not cipher or not cipher.get('Value'):raise CollectorError('tls_required')
            cursor.execute(GRANTS_QUERY)
            verify_grants([next(iter(row.values())) for row in cursor.fetchall()],settings.database,allow_elevated_account=settings.allow_elevated_account)
            cursor.execute(COLUMNS_QUERY,(settings.database,))
            columns={(row['table_name'],row['column_name']) for row in cursor.fetchall()}
            required={('appointments',name) for name in SOURCE_FIELDS}|{('branches',name) for name in ('id','code','timezone_name')}
            if not required<=columns:raise CollectorError('schema')
            cursor.execute('START TRANSACTION')
            try:yield HistoricalReader(cursor,list(branches),page_size,max_rows)
            finally:connection.rollback()

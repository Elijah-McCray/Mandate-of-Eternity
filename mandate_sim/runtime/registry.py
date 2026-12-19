"""Shared observer query registry and explicit domain action routing."""

from dataclasses import dataclass
from typing import Callable

from mandate_sim.runtime import scheduler, tasks


@dataclass(frozen=True)
class Query:
    """
     * Query data and behavior.
    """
    command: str
    subject: str
    display: Callable
    paginated: bool = True
    global_query: bool = False

    def invoke(self, db, args):
        """
         * Invoke.
         *
         * Parameters: db, args.
        """
        if self.global_query:
            if len(args) not in ((0, 1) if self.paginated else (0,)):
                raise ValueError(self.usage)
            if self.paginated:
                page = int(args[0]) if args else 1
                if not 1 <= page <= 1000000:
                    raise ValueError('Page out of range')
                self.display(db, page)
            else:
                self.display(db)
            return
        if len(args) not in ((1, 2) if self.paginated else (1,)):
            raise ValueError(self.usage)
        identity = int(args[0])
        if not 1 <= identity <= scheduler.MAX_TICK:
            raise ValueError('Expected a positive signed 64-bit identity')
        if self.paginated:
            page = int(args[1]) if len(args) == 2 else 1
            if not 1 <= page <= 1000000:
                raise ValueError('Page out of range')
            self.display(db, identity, page)
        else:
            self.display(db, identity)

    @property
    def usage(self):
        """
         * Usage.
        """
        return self.command + (f' {self.subject}' if self.subject else '') + (' [PAGE]' if self.paginated else '')


class Registry:
    """
     * Registry data and behavior.
    """
    def __init__(self):
        self.actions = {}
        self.queries = {}
        self.events = {'work_due': tasks.handler(self.actions)}

    def register(self, *, actions=None, queries=(), events=None):
        """
         * Register.
         *
         * Parameters: actions, queries, events.
        """
        for target, source in ((self.actions, actions or {}), (self.events, events or {})):
            for name, handler in source.items():
                if not name or name in target or not callable(handler):
                    raise ValueError(f'Invalid or duplicate handler {name}')
                target[name] = handler
        for query in queries:
            if query.command in self.queries:
                raise ValueError(f'Duplicate command {query.command}')
            self.queries[query.command] = query

    def help(self):
        """
         * Help.
        """
        print('Observer queries | world state, including information hidden from residents')
        for key in sorted(self.queries):
            print('  '+self.queries[key].usage)

    def dispatch(self, db, command, args):
        """
         * Dispatch.
         *
         * Parameters: db, command, args.
        """
        if command == 'queries':
            self.help()
            return True
        descriptor = self.queries.get(command)
        if descriptor is None:
            return False
        readonly = db.execute('PRAGMA query_only').fetchone()[0]
        try:
            db.execute('PRAGMA query_only=ON')
            descriptor.invoke(db, args)
        finally:
            if not readonly:
                db.execute('PRAGMA query_only=OFF')
        return True


def page_rows(db, sql, args, page, size=15):
    """
     * Page rows.
     *
     * Parameters: db, sql, args, page, size.
    """
    if not 1 <= page <= 1000000 or not 1 <= size <= 100:
        raise ValueError('Invalid query window')
    rows = db.execute(sql+' LIMIT ? OFFSET ?', (*args, size+1, (page-1)*size)).fetchall()
    if not rows:
        print('No records on this page.')
    yield from rows[:size]
    if len(rows) > size:
        print(f'More records on page {page+1}.')

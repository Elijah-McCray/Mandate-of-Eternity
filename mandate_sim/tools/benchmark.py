"""Per-phase measurements and optional SQLite information for scale work."""

from collections import defaultdict
from dataclasses import dataclass
from statistics import median
from time import perf_counter


@dataclass
class StageMeter:
    """
     * Stage meter data and behavior.
    """
    values: dict
    last: float
    total_start: float

    @classmethod
    def start(cls):
        """
         * Start.
        """
        now=perf_counter()
        return cls({},now,now)

    def record(self, phase):
        """
         * Record.
         *
         * Parameters: phase.
        """
        now=perf_counter()
        self.values[phase]=self.values.get(phase,0.0)+(now-self.last)
        self.last=now

    def result(self):
        """
         * Result.
        """
        return self.last-self.total_start,self.values.copy()


def mark(meter, phase):
    """
     * Mark.
     *
     * Parameters: meter, phase.
    """
    if meter is not None:
        meter.record(phase)


def info(db):
    """
     * Info.
     *
     * Parameters: db.
    """
    sqlite,=db.execute('SELECT sqlite_version()').fetchone()
    pages,=db.execute('PRAGMA page_count').fetchone()
    page_size,=db.execute('PRAGMA page_size').fetchone()
    free,=db.execute('PRAGMA freelist_count').fetchone()
    wal,=db.execute('PRAGMA journal_mode').fetchone()
    print(f'SQLite {sqlite} | {wal.upper()} | allocated {pages*page_size/1048576:.1f} MiB '
          f'| reusable {free*page_size/1048576:.1f} MiB')


def print_year(year, meter):
    """
     * Print year.
     *
     * Parameters: year, meter.
    """
    total,steps=meter.result()
    phases=sorted(steps.items(),key=lambda item: -item[1])
    print(f'Year {year:,} detailed timing {total:.3f}s')
    for name,seconds in phases:
        print(f'  {name:<24} {seconds:.3f}s')


def advance(world, years):
    """
     * Advance.
     *
     * Parameters: world, years.
    """
    if not 1<=years<=100:
        raise ValueError('Profile 1 to 100 years at once.')
    totals=[]
    phases=defaultdict(list)
    for _ in range(years):
        meter=StageMeter.start()
        births,deaths,advances=world.step(meter)
        total,values=meter.result()
        totals.append(total)
        for key,value in values.items():
            phases[key].append(value)
        print(f'Year {world.year:,} | {births:,} births | {deaths:,} deaths | {advances:,} breakthroughs | {total:.3f}s')
    print(f'Year step median {median(totals):.3f}s | slowest {max(totals):.3f}s')
    for name,measurements in sorted(phases.items(),key=lambda item: -sum(item[1])):
        print(f'  {name:<24} median {median(measurements):.3f}s | total {sum(measurements):.3f}s')
    info(world.db)


def command(world, args):
    """
     * Command.
     *
     * Parameters: world, args.
    """
    if not args:
        info(world.db)
    elif len(args)==1:
        advance(world,int(args[0]))
    else:
        raise ValueError('Use profile to see database size or profile YEARS to advance and measure.')

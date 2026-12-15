"""Release domain escrow as soon as a work order closes."""


def close(db, order, tick, status):
    from mandate_sim.runtime import scheduler

    year=tick//scheduler.DAYS_PER_YEAR
    if order.activity=='produce service':
        from mandate_sim.economy import production

        if db.execute('SELECT 1 FROM production_orders WHERE work=? AND settled IS NULL',
                      (order.id,)).fetchone():
            production.pay(db,order.id,year,0,status)
        held=db.execute("""SELECT site,units FROM process_equipment_holds
            WHERE work=? AND released_year IS NULL""",(order.id,)).fetchone()
        if held:
            site,units=held
            db.execute('UPDATE settlement_economy SET tools=tools+? WHERE settlement=?',(units,site))
            db.execute("""UPDATE process_equipment_holds SET released_year=?,release_reason=?
                WHERE work=? AND released_year IS NULL""",(year,status,order.id))
    elif order.activity=='give lecture':
        from mandate_sim.institutions import lectures

        lectures.refund(db,order.id,year,status)
    elif order.activity in ('research foundation','adopt architecture','teach architecture'):
        from mandate_sim.cultivation import architecture_research

        architecture_research.close(db,order,year,status,tick)
    elif order.activity=='discuss curriculum':
        from mandate_sim.institutions import colloquia

        colloquia.close(db,order,year,status,tick)
    elif order.activity=='demonstrate craft':
        from mandate_sim.economy import craft_lessons

        craft_lessons.close(db,order,year,status,tick)
    elif order.activity=='reconstruct craft':
        from mandate_sim.economy import craft_rediscovery

        craft_rediscovery.close(db,order,year,status)
    elif order.activity=='tutor pupil':
        from mandate_sim.population import school_tutoring

        school_tutoring.close(db,order,year,status,tick)
    elif order.activity=='repair civic building':
        from mandate_sim.economy import civic_maintenance_work

        civic_maintenance_work.settle(db,order,tick,False)
    elif order.activity=='repair household object':
        from mandate_sim.economy import household_repairs

        household_repairs.settle(db,order,year,False)

"""Release domain escrow as soon as a work order closes."""


def close(db, order, tick, status):
    """Close.

    Parameters: db, order, tick, status.
    """
    from mandate_sim.runtime import scheduler

    year = tick // scheduler.DAYS_PER_YEAR
    from mandate_sim.cultivation import foundations, structure_work

    if order.activity in foundations.PRACTICES or order.activity == 'adopt architecture':
        structure_work.close(db, order, tick, status)
    if order.activity == 'provide spiritual care':
        from mandate_sim.population import spiritual_care

        spiritual_care.close(db, order, tick, status)
    elif order.activity == 'attempt breakthrough':
        from mandate_sim.cultivation import advancement

        advancement.close(db, order, tick, status)
    elif order.activity == 'record household will':
        from mandate_sim.population import household_wills

        household_wills.close(db, order.id, tick, status)
    elif order.activity == 'maintain formation':
        from mandate_sim.cultivation import formation_work

        formation_work.close(db, order, tick, status)
    elif order.activity == 'construct formation':
        from mandate_sim.cultivation import formation_work

        formation_work.close_build(db, order, tick, status)
    elif order.activity == 'inscribe talismans':
        from mandate_sim.cultivation import talisman_work

        talisman_work.close(db, order, tick, status)
    elif order.activity == 'refine artifact':
        from mandate_sim.cultivation import artifact_work

        artifact_work.close(db, order, tick, status)
    elif order.activity == 'brew alchemy batch':
        from mandate_sim.cultivation import alchemy_work

        alchemy_work.close(db, order, tick, status)
    elif order.activity == 'copy archive folio':
        from mandate_sim.institutions import archive_work

        archive_work.close(db, order, tick, status)
    elif order.activity == 'restore habitat':
        from mandate_sim.world import restoration

        restoration.close(db, order, tick, status)
    elif order.activity == 'produce service':
        from mandate_sim.economy import production

        production.close(db, order.id, tick, status)
    elif order.activity in ('give lecture', 'guided practice'):
        from mandate_sim.cultivation import group_practice
        from mandate_sim.institutions import lectures
        group_practice.close(db, order, tick, status)
        if order.activity == 'give lecture':
            lectures.refund(db, order.id, year, status)
    elif order.activity in ('research foundation', 'adopt architecture', 'teach architecture'):
        from mandate_sim.cultivation import architecture_research

        architecture_research.close(db, order, year, status, tick)
    elif order.activity == 'discuss curriculum':
        from mandate_sim.institutions import colloquia

        colloquia.close(db, order, year, status, tick)
    elif order.activity == 'demonstrate craft':
        from mandate_sim.economy import craft_lessons

        craft_lessons.close(db, order, year, status, tick)
    elif order.activity == 'reconstruct craft':
        from mandate_sim.economy import craft_rediscovery, material_holds

        material_holds.settle(db, order.id, tick, consume=status in ('completed', 'failed'))
        craft_rediscovery.close(db, order, year, status)
    elif order.activity == 'tutor pupil':
        from mandate_sim.population import school_tutoring

        school_tutoring.close(db, order, year, status, tick)
    elif order.activity == 'teach local technique':
        from mandate_sim.cultivation import local_lessons

        local_lessons.close(db, order, tick, status)
    elif order.activity == 'write manuscript':
        from mandate_sim.cultivation import manuscript_writing

        manuscript_writing.close(db, order, tick, status)
    elif order.activity == 'study manuscript':
        from mandate_sim.cultivation import manuscript_studies

        manuscript_studies.close(db, order.id, tick, status)
    elif order.activity == 'design technique':
        from mandate_sim.cultivation import technique_trials

        technique_trials.close(db, order.id, tick, status)
    elif order.activity == 'replicate technique':
        from mandate_sim.cultivation import replications

        replications.close(db, order, tick, status)
    elif order.activity == 'repair civic building':
        from mandate_sim.economy import civic_maintenance_work

        civic_maintenance_work.settle(db, order, tick, False)
    elif order.activity == 'repair household object':
        from mandate_sim.economy import household_repairs

        household_repairs.settle(db, order, tick, False)

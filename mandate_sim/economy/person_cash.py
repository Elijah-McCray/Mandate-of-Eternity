"""Common cash transfer primitives for the detailed budget economy.

Budget accounts are discretionary balances, separate from the family estate.
People without a budget receive payments in the existing personal ledger.
No transfer credits a non-existent account or silently creates a balance.
"""


def credit(db, person, amount, *, year=None, source='late cash receipt'):
    if amount < 0:
        raise ValueError('Negative credit')
    if not amount:
        return True
    if db.execute('SELECT 1 FROM people WHERE id=? AND death IS NOT NULL', (person,)).fetchone():
        # A closed estate must not receive a new unallocated wallet balance.
        from mandate_sim.population.estate_settlement import settle_late_receipt
        if year is None:
            year=int(db.execute("SELECT value FROM meta WHERE key='year'").fetchone()[0])
        if settle_late_receipt(db, person, amount, year, source):
            return True
    if db.execute('UPDATE household_budgets SET savings=savings+? WHERE head_person=?',
                  (amount, person)).rowcount:
        return True
    return bool(db.execute('''INSERT INTO personal_savings(person,amount)
        SELECT id,? FROM people WHERE id=?
        ON CONFLICT(person) DO UPDATE SET amount=amount+excluded.amount''',
        (amount, person)).rowcount)


def balance(db, person):
    row = db.execute('SELECT savings FROM household_budgets WHERE head_person=?', (person,)).fetchone()
    if row is not None:
        return row[0]
    row = db.execute('SELECT amount FROM personal_savings WHERE person=?', (person,)).fetchone()
    return row[0] if row else 0


def estate_balance(db, person):
    """Liquid assets across both ledgers, for probate only."""
    row=db.execute('''SELECT coalesce((SELECT savings FROM household_budgets WHERE head_person=p.id),0)
        + coalesce((SELECT amount FROM personal_savings WHERE person=p.id),0)
        FROM people p WHERE p.id=? AND p.death IS NOT NULL''', (person,)).fetchone()
    return row[0] if row else 0


def debit_estate(db, person, amount):
    """Spend actual combined funds without changing normal wallet ownership."""
    if amount < 0:
        raise ValueError('Negative estate debit')
    if not amount:
        return True
    if estate_balance(db,person)<amount:
        return False
    budget = db.execute('SELECT savings FROM household_budgets WHERE head_person=?',(person,)).fetchone()
    first=min(amount,budget[0]) if budget else 0
    second=amount-first
    db.execute('SAVEPOINT estate_cash_debit')
    try:
        if first and not db.execute('UPDATE household_budgets SET savings=savings-? WHERE head_person=? AND savings>=?',
                                    (first,person,first)).rowcount:
            raise ValueError('Estate budget changed during debit')
        if second and not db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=? AND amount>=?',
                                     (second,person,second)).rowcount:
            raise ValueError('Estate personal funds changed during debit')
        db.execute('RELEASE estate_cash_debit')
    except Exception:
        db.execute('ROLLBACK TO estate_cash_debit')
        db.execute('RELEASE estate_cash_debit')
        raise
    return True


def debit(db, person, amount):
    if amount < 0:
        raise ValueError('Negative debit')
    if not amount:
        return True
    if db.execute('SELECT 1 FROM household_budgets WHERE head_person=?', (person,)).fetchone():
        return bool(db.execute('UPDATE household_budgets SET savings=savings-? WHERE head_person=? AND savings>=?',
                               (amount, person, amount)).rowcount)
    return bool(db.execute('UPDATE personal_savings SET amount=amount-? WHERE person=? AND amount>=?',
                           (amount, person, amount)).rowcount)


def transfer(db, payer, payee, amount):
    if payer == payee or not db.execute('SELECT 1 FROM people WHERE id=?', (payee,)).fetchone():
        return False
    if not debit(db, payer, amount):
        return False
    if not credit(db, payee, amount):
        raise ValueError(f'Cannot credit person #{payee}')
    return True

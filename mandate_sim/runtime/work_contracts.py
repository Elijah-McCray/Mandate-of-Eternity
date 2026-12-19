"""Typed payload contracts for scheduled work orders."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Contract:
    """
     * Contract data and behavior.
    """
    slot: str
    fields: tuple

    def validate(self, slot, context):
        """
         * Validate.
         *
         * Parameters: slot, context.
        """
        if slot!=self.slot or not isinstance(context,dict):
            raise ValueError('Invalid work slot or context')
        if set(context)!={name for name,_ in self.fields}:
            raise ValueError('Work context has missing or unexpected fields')
        for name,kind in self.fields:
            if type(context[name]) is not kind:
                raise ValueError(f'Invalid work field {name}')
        return context


CONTRACTS={}


def register(activity, slot, **fields):
    """
     * Register.
     *
     * Parameters: activity, slot.
    """
    if activity in CONTRACTS:
        raise ValueError(f'Duplicate work contract {activity}')
    CONTRACTS[activity]=Contract(slot,tuple(fields.items()))


def validate(activity, slot, context):
    """
     * Validate.
     *
     * Parameters: activity, slot, context.
    """
    contract=CONTRACTS.get(activity)
    if contract is None:
        raise ValueError(f'Unknown work activity {activity}')
    return contract.validate(slot,context)

"""Separate approved visual digit targets from unverified roster identities."""

try:
    from .jersey_model import JERSEY_LABELS
except ImportError:
    from jersey_model import JERSEY_LABELS


def number_supervision(record, roster_numbers=None):
    if not isinstance(record, dict):
        raise ValueError('Review record must be a mapping')
    readability = record.get('readability')
    approved = record.get('human_approved', False)
    if readability not in ('readable', 'unreadable', 'uncertain', 'unreviewed') or type(approved) is not bool:
        raise ValueError('Review readability and approval must be explicit valid values')
    if roster_numbers is not None and (
            not isinstance(roster_numbers, (set, frozenset))
            or any(not isinstance(number, str) or number not in JERSEY_LABELS for number in roster_numbers)):
        raise ValueError('Roster context must be a set of valid number strings')
    result = {'number_training_eligible': False, 'number_target': None,
              'identity_verified': False, 'roster_conflict': None,
              'reason': 'unconfirmed_visual_number'}
    number = record.get('number')
    if readability in ('unreadable', 'uncertain'):
        if number is not None:
            raise ValueError('Unreadable or uncertain crops cannot carry a confirmed number target')
        result['reason'] = readability
        return result
    if readability != 'readable' or not approved:
        return result
    if not isinstance(number, str) or number not in JERSEY_LABELS:
        raise ValueError('Approved readable crops require a valid exact number string')
    result.update(number_training_eligible=True, number_target=number,
                  roster_conflict=None if roster_numbers is None else number not in roster_numbers,
                  reason='confirmed_visual_number_not_player_identity')
    return result

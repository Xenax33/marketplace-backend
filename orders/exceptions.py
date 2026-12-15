from core.exceptions import ConflictError


class CheckoutConflictError(ConflictError):
    default_message = 'Your cart changed during checkout. Please review it.'

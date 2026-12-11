"""Exceptions raised by stagg_ekg_pro."""


class KettleError(Exception):
    """Base class for every error this library raises."""


class KettleConnectionError(KettleError):
    """The kettle could not be reached, or it closed the connection."""


class KettleTimeoutError(KettleConnectionError):
    """The kettle did not answer in time."""


class LostContactError(KettleConnectionError):
    """Contact with the kettle was lost while it was heating, and did not come back in time.

    The kettle may still be heating. Its own protections still apply (it switches off when it runs
    dry and ends the hold on its own timer), but this library is no longer watching it. `status` is
    the last reading received.
    """

    def __init__(self, message: str, status=None) -> None:
        super().__init__(message)
        self.status = status


class InvalidResponseError(KettleError):
    """The kettle answered with something this library cannot parse."""


class UnsupportedFirmwareError(KettleError):
    """The kettle runs firmware without the endpoints this library needs (1.2.26 or newer)."""


class CommandUncertainError(KettleError):
    """A command was sent, but reading the kettle back did not confirm it took effect.

    The command is never re-sent automatically: the kettle may still apply it late, and replaying
    heating commands blindly is unsafe. Read the status and decide.
    """


class SafetyError(KettleError):
    """A safety check refused the request before anything was sent to the kettle."""


class SafetyStop(KettleError):
    """A safety check stopped heating while it was running. The kettle has been switched off.

    `reason` is a short machine-readable code, `status` the reading that triggered the stop.
    """

    def __init__(self, reason: str, message: str, status=None) -> None:
        super().__init__(message)
        self.reason = reason
        self.status = status

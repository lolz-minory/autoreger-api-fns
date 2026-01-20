class RegistrationError(Exception):
    pass


class CaptchaError(RegistrationError):
    pass


class EmailError(RegistrationError):
    pass


class ActivationError(RegistrationError):
    pass


class TokenExtractionError(RegistrationError):
    pass


class ProxyError(Exception):
    pass

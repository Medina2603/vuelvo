"""Password links: "forgot password" links last 2 hours; new-owner welcome links 3 days."""

from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.utils.crypto import constant_time_compare
from django.utils.http import base36_to_int

WELCOME_TIMEOUT = 60 * 60 * 24 * 3


class WelcomeTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "vuelvo.accounts.tokens.WelcomeTokenGenerator"

    def check_token(self, user, token):
        if not (user and token):
            return False
        try:
            ts_b36, _ = token.split("-")
            ts = base36_to_int(ts_b36)
        except ValueError:
            return False
        for secret in [self.secret, *self.secret_fallbacks]:
            if constant_time_compare(self._make_token_with_timestamp(user, ts, secret), token):
                break
        else:
            return False
        return (self._num_seconds(self._now()) - ts) <= WELCOME_TIMEOUT


welcome_token_generator = WelcomeTokenGenerator()


class AnyPasswordTokenGenerator:
    """Accepts either kind of link on the 'set new password' page."""

    def check_token(self, user, token):
        return default_token_generator.check_token(
            user, token
        ) or welcome_token_generator.check_token(user, token)

    def make_token(self, user):
        return default_token_generator.make_token(user)


any_password_token_generator = AnyPasswordTokenGenerator()

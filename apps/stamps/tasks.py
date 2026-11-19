import logging

from celery import shared_task
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task
def update_member_passes(member_id: str, notify_reward: bool = False):
    """Propagate a member's new state to Apple Wallet (push) and Google Wallet (PATCH)."""
    from apps.members.models import Member

    member = Member.objects.select_related("program", "business").filter(pk=member_id).first()
    if member is None:
        return
    Member.objects.filter(pk=member.pk).update(pass_updated_at=timezone.now())
    if settings.APPLE_WALLET_ENABLED:
        from apps.wallet_apple.tasks import push_apple_updates

        try:
            push_apple_updates(member_id)
        except Exception:
            logger.exception("Apple push failed for %s", member_id)
    if settings.WALLETWALLET_ENABLED and member.walletwallet_serial:
        from apps.wallet_apple.walletwallet import update_pass

        try:
            update_pass(member)
        except Exception:
            logger.exception("WalletWallet update failed for %s", member_id)
    if settings.GOOGLE_WALLET_ENABLED:
        from apps.wallet_google.services import sync_member_object

        try:
            sync_member_object(member, notify_reward=notify_reward)
        except Exception:
            logger.exception("Google sync failed for %s", member_id)


@shared_task
def refresh_program(program_id: str):
    from apps.programs.models import LoyaltyProgram

    program = LoyaltyProgram.objects.select_related("business").filter(pk=program_id).first()
    if program is None:
        return
    if settings.GOOGLE_WALLET_ENABLED:
        from apps.wallet_google.services import upsert_class

        try:
            upsert_class(program)
        except Exception:
            logger.exception("Google class sync failed for %s", program_id)
    for member_id in program.members.filter(is_active=True).values_list("pk", flat=True):
        update_member_passes(str(member_id))


@shared_task
def expire_rewards_task():
    from .services import expire_rewards

    return expire_rewards()

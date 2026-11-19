"""JSON endpoints used by the scanner screen. Always scoped to request.business."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q
from django.utils import timezone
from django.utils.timesince import timesince
from rest_framework import serializers, status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.members.models import Member
from apps.members.services import enroll

from .services import CooldownError, StampError, add_stamps, redeem_reward


class HasBusiness(BasePermission):
    message = "No perteneces a ningún negocio."

    def has_permission(self, request, view):
        return bool(request.business) and request.business.is_active


def parse_code(raw: str) -> str:
    code = (raw or "").strip().upper()
    if code.startswith("SC1:"):
        code = code[4:]
    return code.replace(" ", "").replace("-", "")


def member_json(member: Member) -> dict:
    program = member.program
    tz = ZoneInfo(member.business.timezone)
    now = timezone.now()
    cooldown_left = 0
    if program.stamp_cooldown_minutes and member.last_visit_at:
        end = member.last_visit_at + timedelta(minutes=program.stamp_cooldown_minutes)
        if end > now:
            cooldown_left = int((end - now).total_seconds() // 60) + 1
    last = None
    if member.last_visit_at:
        last = {
            "ago": f"hace {timesince(member.last_visit_at, now).split(',')[0]}",
            "at": member.last_visit_at.astimezone(tz).strftime("%d/%m/%Y %H:%M"),
            "minutes": int((now - member.last_visit_at).total_seconds() // 60),
        }
    return {
        "id": str(member.pk),
        "name": member.name,
        "short_code": member.short_code,
        "email": member.email,
        "progress": member.progress_label,
        "stamps_in_card": member.stamps_in_card,
        "current_stamps": member.current_stamps,
        "required": program.stamps_required,
        "rewards_available": member.rewards_available,
        "reward_title": program.reward_title,
        "total_visits": member.total_visits,
        "last_visit": last,
        "cooldown_left": cooldown_left,
        "is_active": member.is_active,
        "allow_multiple": program.allow_multiple_stamps,
        "max_per_visit": program.max_stamps_per_visit if program.allow_multiple_stamps else 1,
        "icon": program.stamp_icon,
    }


class BaseScanView(APIView):
    permission_classes = [IsAuthenticated, HasBusiness]

    def members(self):
        return Member.objects.select_related("program", "business").filter(
            business=self.request.business
        )

    def get_member(self, member_id):
        try:
            return self.members().get(pk=member_id)
        except (Member.DoesNotExist, ValueError, Exception):
            return None


class LookupView(BaseScanView):
    def post(self, request):
        code = parse_code(request.data.get("code", ""))
        member = self.members().filter(short_code=code).first() if code else None
        if member is None:
            return Response(
                {"error": "No encontramos esa tarjeta en tu negocio."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not member.is_active:
            return Response({"error": "Esta tarjeta fue eliminada."}, status=status.HTTP_410_GONE)
        return Response({"member": member_json(member)})


class StampView(BaseScanView):
    def post(self, request):
        member = self.get_member(request.data.get("member_id"))
        if member is None:
            return Response({"error": "Cliente no encontrado."}, status=404)
        try:
            count = int(request.data.get("count", 1))
        except (TypeError, ValueError):
            count = 1
        force = bool(request.data.get("force")) and request.membership.is_owner
        try:
            result = add_stamps(member, staff=request.user, count=count, force=force)
        except CooldownError as exc:
            return Response(
                {
                    "error": str(exc),
                    "cooldown": True,
                    "can_force": request.membership.is_owner,
                    "member": member_json(member),
                },
                status=status.HTTP_409_CONFLICT,
            )
        except StampError as exc:
            return Response({"error": str(exc)}, status=400)
        return Response(
            {
                "member": member_json(result.member),
                "added": count,
                "reward_unlocked": result.reward_unlocked,
            }
        )


class RedeemView(BaseScanView):
    def post(self, request):
        member = self.get_member(request.data.get("member_id"))
        if member is None:
            return Response({"error": "Cliente no encontrado."}, status=404)
        try:
            result = redeem_reward(member, staff=request.user)
        except StampError as exc:
            return Response({"error": str(exc)}, status=400)
        return Response({"member": member_json(result.member), "redeemed": True})


class SearchView(BaseScanView):
    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response({"results": []})
        digits = "".join(ch for ch in q if ch.isdigit())
        cond = Q(short_code__iexact=parse_code(q)) | Q(email__icontains=q) | Q(name__icontains=q)
        if len(digits) >= 4:
            cond |= Q(phone__contains=digits)
        qs = self.members().filter(is_active=True).filter(cond).order_by("-last_visit_at")[:10]
        return Response({"results": [member_json(m) for m in qs]})


class EnrollSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    consent = serializers.BooleanField()

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError("El cliente debe autorizar el tratamiento de datos.")
        return value


class EnrollView(BaseScanView):
    def post(self, request):
        ser = EnrollSerializer(data=request.data)
        if not ser.is_valid():
            first = next(iter(ser.errors.values()))[0]
            return Response({"error": str(first), "errors": ser.errors}, status=400)
        d = ser.validated_data
        member, created = enroll(
            request.business.program,
            name=d["name"],
            email=d["email"],
            phone=d.get("phone", ""),
            source="staff",
            staff=request.user,
        )
        return Response(
            {"member": member_json(member), "created": created},
            status=201 if created else 200,
        )

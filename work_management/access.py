# work_management/access.py

from django.core.exceptions import PermissionDenied

from identity.models import UserSiteAccess
from organization.models import Site


def get_user_accessible_sites(user):
    active_sites = Site.objects.filter(is_active=True)

    if user.is_superuser:
        return active_sites

    allowed_site_ids = UserSiteAccess.objects.filter(
        user=user,
        is_active=True,
        site__is_active=True,
    ).values_list("site_id", flat=True)

    return active_sites.filter(pk__in=allowed_site_ids)


def user_can_access_site(user, site_id):
    if not user or not user.is_authenticated:
        return False

    return get_user_accessible_sites(user).filter(
        pk=site_id
    ).exists()


def ensure_user_can_access_site(user, site_id):
    if not user_can_access_site(user, site_id):
        raise PermissionDenied(
            "شما به سایت مربوط به این عملیات دسترسی ندارید."
        )


def ensure_user_can_access_work_request(user, work_request):
    ensure_user_can_access_site(
        user,
        work_request.site_id,
    )


def ensure_user_can_access_work_order(user, work_order):
    ensure_user_can_access_site(
        user,
        work_order.site_id,
    )


def ensure_user_can_access_task(user, task):
    ensure_user_can_access_work_order(
        user,
        task.work_order,
    )
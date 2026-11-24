
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .selectors import DashboardSelector


@login_required
def dashboard(request):

    user = request.user

    context = {
        "kpis": DashboardSelector.get_kpis(user),

        "status_summary":
            DashboardSelector.get_work_order_status_summary(user),

        "task_status_summary":
            DashboardSelector.get_task_status_summary(user),

        "my_tasks":
            DashboardSelector.get_my_tasks(user),

        "recent_work_orders":
            DashboardSelector.get_recent_work_orders(user),

    }

    return render(
        request,
        "dashboard/dashboard.html",
        context,
    )

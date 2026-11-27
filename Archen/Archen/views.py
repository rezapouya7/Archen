# PATH: /Archen/Archen/views.py
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from production_line.utils import get_user_role


# We keep dashboard for managers and accountants (including the dedicated admin role);
# other roles are routed to their work page.
@login_required(login_url='/users/login/')
def dashboard_view(request):
    user = request.user
    role = get_user_role(user)
    # Route production_line roles to their daily work entry page.
    # Allow canonical "manager" and "accountant" to see the main dashboard.
    if role and role not in ('manager', 'accountant'):
        return redirect('production_line:work_entry')

    # Manager/Accountant dashboard (keep it minimal as before)
    context = {"production_stages": []}
    return render(request, "dashboard.html", context)

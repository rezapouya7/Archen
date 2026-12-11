# PATH: /Archen/Archen/context_processors.py

from production_line.utils import is_daily_work_administrator


def full_name_context(request):
    if request.user.is_authenticated:
        full_name = getattr(request.user, 'full_name', '') or request.user.username
        return {
            'full_name': full_name,
            'role': getattr(request.user, 'role', ''),
            'is_superuser': request.user.is_superuser,
            'is_daily_work_administrator': is_daily_work_administrator(request.user),
        }
    return {}

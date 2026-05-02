from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count, Sum
from django.utils import timezone
from datetime import timedelta
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
import logging

from products.models import Product
from users.models import User
from transactions.models import Transaction
from campus.models import Report
from management.models import AuditLog, UserSuspension, DailyStats
from campus_market.decorators import admin_required
from campus_market.utils import (
    validate_text_length, get_safe_int, sanitize_text, 
    log_audit_action, paginate_queryset
)

logger = logging.getLogger(__name__)

@login_required
@admin_required
def dashboard(request):
    try:
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)
        
        total_users = User.objects.count()
        new_users_today = User.objects.filter(date_joined__date=today).count()
        
        total_products = Product.objects.count()
        active_products = Product.objects.filter(status='active').count()
        pending_products = Product.objects.filter(status='pending').count()
        
        total_transactions = Transaction.objects.count()
        completed_transactions = Transaction.objects.filter(status='completed').count()
        
        revenue_result = Transaction.objects.filter(status='completed').aggregate(Sum('price'))
        revenue = revenue_result['price__sum'] or 0
        
        pending_reports = Report.objects.filter(status='pending').count()
        
        recent_transactions = Transaction.objects.select_related(
            'buyer', 'seller', 'product'
        ).order_by('-created_at')[:10]
        
        recent_users = User.objects.order_by('-date_joined')[:10]
        
        daily_stats = DailyStats.objects.filter(date__gte=week_ago).order_by('date')
        
        context = {
            'total_users': total_users,
            'new_users_today': new_users_today,
            'total_products': total_products,
            'active_products': active_products,
            'pending_products': pending_products,
            'total_transactions': total_transactions,
            'completed_transactions': completed_transactions,
            'revenue': revenue,
            'pending_reports': pending_reports,
            'recent_transactions': recent_transactions,
            'recent_users': recent_users,
            'daily_stats': daily_stats,
        }
        
        logger.info(f'Admin {request.user.username} accessed dashboard')
        return render(request, 'management/dashboard.html', context)
        
    except Exception as e:
        logger.error(f'Error in dashboard view: {e}', exc_info=True)
        messages.error(request, '系统错误，请稍后重试')
        return render(request, 'management/dashboard.html', {
            'total_users': 0,
            'new_users_today': 0,
            'total_products': 0,
            'active_products': 0,
            'pending_products': 0,
            'total_transactions': 0,
            'completed_transactions': 0,
            'revenue': 0,
            'pending_reports': 0,
            'recent_transactions': [],
            'recent_users': [],
            'daily_stats': [],
        })

@login_required
@admin_required
def product_audit_list(request):
    status = request.GET.get('status', 'pending')
    
    valid_statuses = ['pending', 'active', 'rejected', 'sold', 'offline', 'draft']
    if status not in valid_statuses:
        status = 'pending'
    
    products_qs = Product.objects.filter(
        status=status
    ).select_related(
        'seller', 'category'
    ).order_by('-created_at')
    
    products, paginator = paginate_queryset(request, products_qs, per_page=20)
    
    logger.info(f'Admin {request.user.username} viewed product audit list with status: {status}')
    
    return render(request, 'management/product_audit.html', {
        'products': products,
        'current_status': status,
        'paginator': paginator,
    })

@login_required
@admin_required
def product_audit_action(request, pk):
    product = get_object_or_404(Product, pk=pk)
    
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        reason = request.POST.get('reason', '').strip()
        
        reason = sanitize_text(reason)
        
        is_valid, error_msg = validate_text_length(reason, max_length=500, field_name='原因')
        if not is_valid:
            messages.error(request, error_msg)
            return render(request, 'management/product_audit_detail.html', {'product': product})
        
        if action == 'approve':
            product.status = 'active'
            product.publish_at = timezone.now()
            audit_action = 'approve'
            success_msg = '商品已通过审核'
        elif action == 'reject':
            product.status = 'rejected'
            audit_action = 'reject'
            success_msg = '商品审核不通过'
        else:
            logger.warning(f'Admin {request.user.username} attempted invalid action: {action} on product {pk}')
            messages.error(request, '无效操作')
            return redirect('management:product_audit_list')
        
        try:
            product.save()
            
            log_audit_action(
                user=request.user,
                action=audit_action,
                target_type='product',
                target_id=product.id,
                target_name=product.title,
                reason=reason,
            )
            
            logger.info(f'Admin {request.user.username} {audit_action} product {pk}')
            messages.success(request, success_msg)
            
        except Exception as e:
            logger.error(f'Error during product audit: {e}', exc_info=True)
            messages.error(request, '操作失败，请稍后重试')
    
    return render(request, 'management/product_audit_detail.html', {'product': product})

@login_required
@admin_required
def user_list(request):
    users_qs = User.objects.all().order_by('-date_joined')
    users, paginator = paginate_queryset(request, users_qs, per_page=20)
    
    logger.info(f'Admin {request.user.username} viewed user list')
    
    return render(request, 'management/users.html', {
        'users': users,
        'paginator': paginator,
    })

@login_required
@admin_required
def user_suspend(request, user_id):
    target_user = get_object_or_404(User, id=user_id)
    
    if target_user.is_superuser:
        logger.warning(f'Admin {request.user.username} attempted to suspend superuser {target_user.username}')
        messages.error(request, '无法封禁超级管理员')
        return redirect('management:user_list')
    
    if target_user == request.user:
        logger.warning(f'Admin {request.user.username} attempted to suspend themselves')
        messages.error(request, '无法封禁自己的账号')
        return redirect('management:user_list')
    
    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()
        days = request.POST.get('days', '').strip()
        
        reason = sanitize_text(reason)
        
        if not reason:
            messages.error(request, '请填写封禁原因')
            return render(request, 'management/user_suspend.html', {'user': target_user})
        
        is_valid, error_msg = validate_text_length(reason, min_length=5, max_length=500, field_name='封禁原因')
        if not is_valid:
            messages.error(request, error_msg)
            return render(request, 'management/user_suspend.html', {'user': target_user})
        
        end_date = None
        if days:
            try:
                days_int = int(days)
                if days_int < 1 or days_int > 365:
                    messages.error(request, '封禁天数应在1-365天之间')
                    return render(request, 'management/user_suspend.html', {'user': target_user})
                end_date = timezone.now() + timedelta(days=days_int)
            except ValueError:
                messages.error(request, '无效的天数格式')
                return render(request, 'management/user_suspend.html', {'user': target_user})
        
        try:
            UserSuspension.objects.create(
                user=target_user,
                admin=request.user,
                reason=reason,
                start_date=timezone.now(),
                end_date=end_date,
            )
            
            log_audit_action(
                user=request.user,
                action='suspend',
                target_type='user',
                target_id=target_user.id,
                target_name=target_user.username,
                reason=reason,
            )
            
            logger.warning(f'Admin {request.user.username} suspended user {target_user.username}')
            messages.success(request, f'用户 {target_user.username} 已被封禁')
            
        except IntegrityError:
            logger.error(f'Duplicate suspension for user {target_user.username}')
            messages.error(request, '该用户已有生效的封禁记录')
        except Exception as e:
            logger.error(f'Error during user suspension: {e}', exc_info=True)
            messages.error(request, '操作失败，请稍后重试')
        
        return redirect('management:user_list')
    
    return render(request, 'management/user_suspend.html', {'user': target_user})

@login_required
@admin_required
def report_list(request):
    status = request.GET.get('status', 'pending')
    
    valid_statuses = ['pending', 'processing', 'resolved', 'rejected']
    if status not in valid_statuses:
        status = 'pending'
    
    reports_qs = Report.objects.filter(
        status=status
    ).select_related(
        'reporter', 'reported_user', 'product', 'handler'
    ).order_by('-created_at')
    
    reports, paginator = paginate_queryset(request, reports_qs, per_page=20)
    
    logger.info(f'Admin {request.user.username} viewed report list with status: {status}')
    
    return render(request, 'management/reports.html', {
        'reports': reports,
        'current_status': status,
        'paginator': paginator,
    })

@login_required
@admin_required
def report_handle(request, pk):
    report = get_object_or_404(Report.objects.select_related('reporter', 'reported_user', 'product'), pk=pk)
    
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        result = request.POST.get('result', '').strip()
        
        result = sanitize_text(result)
        
        if not result:
            messages.error(request, '请填写处理结果')
            return render(request, 'management/report_detail.html', {'report': report})
        
        is_valid, error_msg = validate_text_length(result, min_length=5, max_length=1000, field_name='处理结果')
        if not is_valid:
            messages.error(request, error_msg)
            return render(request, 'management/report_detail.html', {'report': report})
        
        if action == 'resolve':
            report.status = 'resolved'
            audit_action = 'resolve'
        elif action == 'reject':
            report.status = 'rejected'
            audit_action = 'reject'
        else:
            logger.warning(f'Admin {request.user.username} attempted invalid action: {action} on report {pk}')
            messages.error(request, '无效操作')
            return redirect('management:report_list')
        
        try:
            report.handler = request.user
            report.handle_result = result
            report.handled_at = timezone.now()
            report.save()
            
            log_audit_action(
                user=request.user,
                action=audit_action,
                target_type='report',
                target_id=report.id,
                target_name=f"举报 #{report.id}",
                reason=result,
            )
            
            logger.info(f'Admin {request.user.username} handled report {pk} with action: {action}')
            messages.success(request, '举报已处理')
            
        except Exception as e:
            logger.error(f'Error during report handling: {e}', exc_info=True)
            messages.error(request, '操作失败，请稍后重试')
        
        return redirect('management:report_list')
    
    return render(request, 'management/report_detail.html', {'report': report})

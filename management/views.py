from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db.models import Count, Sum
from django.utils import timezone
from datetime import timedelta
from products.models import Product, ProductComment
from users.models import User
from transactions.models import Transaction, Review
from campus.models import Report
from management.models import AuditLog, UserSuspension, DailyStats

def is_admin(user):
    return user.is_staff or user.is_superuser

@login_required
@user_passes_test(is_admin)
def dashboard(request):
    today = timezone.now().date()
    week_ago = today - timedelta(days=7)
    
    total_users = User.objects.count()
    new_users_today = User.objects.filter(date_joined__date=today).count()
    
    total_products = Product.objects.count()
    active_products = Product.objects.filter(status='active').count()
    pending_products = Product.objects.filter(status='pending').count()
    
    total_transactions = Transaction.objects.count()
    completed_transactions = Transaction.objects.filter(status='completed').count()
    revenue = Transaction.objects.filter(status='completed').aggregate(Sum('price'))['price__sum'] or 0
    
    pending_reports = Report.objects.filter(status='pending').count()
    
    recent_transactions = Transaction.objects.select_related('buyer', 'seller', 'product').order_by('-created_at')[:10]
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
    return render(request, 'management/dashboard.html', context)

@login_required
@user_passes_test(is_admin)
def product_audit_list(request):
    status = request.GET.get('status', 'pending')
    products = Product.objects.filter(status=status).select_related('seller', 'category')
    
    return render(request, 'management/product_audit.html', {
        'products': products,
        'current_status': status,
    })

@login_required
@user_passes_test(is_admin)
def product_audit_action(request, pk):
    product = get_object_or_404(Product, pk=pk)
    
    if request.method == 'POST':
        action = request.POST.get('action')
        reason = request.POST.get('reason', '')
        
        if action == 'approve':
            product.status = 'active'
            product.publish_at = timezone.now()
            audit_action = 'approve'
        elif action == 'reject':
            product.status = 'rejected'
            audit_action = 'reject'
        else:
            messages.error(request, '无效操作')
            return redirect('management:product_audit_list')
        
        product.save()
        
        AuditLog.objects.create(
            admin=request.user,
            action=audit_action,
            target_type='product',
            target_id=product.id,
            target_name=product.title,
            reason=reason,
        )
        
        messages.success(request, f'商品已{"通过" if action == "approve" else "拒绝"}审核')
        return redirect('management:product_audit_list')
    
    return render(request, 'management/product_audit_detail.html', {'product': product})

@login_required
@user_passes_test(is_admin)
def user_list(request):
    users = User.objects.all().order_by('-date_joined')
    return render(request, 'management/users.html', {'users': users})

@login_required
@user_passes_test(is_admin)
def user_suspend(request, user_id):
    user = get_object_or_404(User, id=user_id)
    
    if request.method == 'POST':
        reason = request.POST.get('reason')
        days = request.POST.get('days')
        
        end_date = None
        if days:
            end_date = timezone.now() + timedelta(days=int(days))
        
        UserSuspension.objects.create(
            user=user,
            admin=request.user,
            reason=reason,
            start_date=timezone.now(),
            end_date=end_date,
        )
        
        AuditLog.objects.create(
            admin=request.user,
            action='suspend',
            target_type='user',
            target_id=user.id,
            target_name=user.username,
            reason=reason,
        )
        
        messages.success(request, f'用户 {user.username} 已被封禁')
        return redirect('management:user_list')
    
    return render(request, 'management/user_suspend.html', {'user': user})

@login_required
@user_passes_test(is_admin)
def report_list(request):
    status = request.GET.get('status', 'pending')
    reports = Report.objects.filter(status=status).select_related('reporter', 'reported_user', 'product')
    
    return render(request, 'management/reports.html', {
        'reports': reports,
        'current_status': status,
    })

@login_required
@user_passes_test(is_admin)
def report_handle(request, pk):
    report = get_object_or_404(Report, pk=pk)
    
    if request.method == 'POST':
        action = request.POST.get('action')
        result = request.POST.get('result', '')
        
        if action == 'resolve':
            report.status = 'resolved'
        elif action == 'reject':
            report.status = 'rejected'
        else:
            messages.error(request, '无效操作')
            return redirect('management:report_list')
        
        report.handler = request.user
        report.handle_result = result
        report.handled_at = timezone.now()
        report.save()
        
        AuditLog.objects.create(
            admin=request.user,
            action='resolve' if action == 'resolve' else 'reject',
            target_type='report',
            target_id=report.id,
            target_name=f"举报 #{report.id}",
            reason=result,
        )
        
        messages.success(request, '举报已处理')
        return redirect('management:report_list')
    
    return render(request, 'management/report_detail.html', {'report': report})

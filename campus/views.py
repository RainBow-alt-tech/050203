from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone
from datetime import timedelta
import logging

from .models import Campus, PickupPoint, Report
from .forms import ReportForm
from products.models import Product
from users.models import User
from campus_market.utils import (
    validate_text_length, validate_file_size, validate_image_type,
    sanitize_text, get_safe_int, paginate_queryset
)

logger = logging.getLogger(__name__)

def campus_list(request):
    try:
        campuses = Campus.objects.filter(is_active=True).prefetch_related('pickup_points').order_by('sort_order')
        return render(request, 'campus/list.html', {'campuses': campuses})
    except Exception as e:
        logger.error(f'Error in campus_list: {e}', exc_info=True)
        return render(request, 'campus/list.html', {'campuses': []})

def pickup_points(request, campus_id):
    try:
        campus_id = get_safe_int(campus_id, default=0)
        if campus_id == 0:
            messages.error(request, '无效的校区ID')
            return redirect('campus:campus_list')
        
        campus = get_object_or_404(Campus, id=campus_id)
        pickup_points_list = PickupPoint.objects.filter(
            campus=campus, 
            is_active=True
        ).order_by('sort_order')
        
        return render(request, 'campus/pickup_points.html', {
            'campus': campus, 
            'pickup_points': pickup_points_list
        })
        
    except Exception as e:
        logger.error(f'Error in pickup_points: {e}', exc_info=True)
        messages.error(request, '获取自提点信息失败')
        return redirect('campus:campus_list')

@login_required
def report_create(request):
    target_type = request.GET.get('type', '').strip()
    target_id_str = request.GET.get('id', '').strip()
    target_id = get_safe_int(target_id_str, default=0)
    target = None
    
    valid_target_types = ['product', 'user', 'comment', 'message']
    if target_type and target_type not in valid_target_types:
        logger.warning(f'User {request.user.username} attempted report with invalid type: {target_type}')
        target_type = ''
    
    if target_type == 'product' and target_id > 0:
        try:
            target = Product.objects.get(id=target_id)
        except Product.DoesNotExist:
            logger.warning(f'User {request.user.username} attempted to report non-existent product: {target_id}')
            messages.error(request, '商品不存在')
            return redirect('products:product_list')
    elif target_type == 'user' and target_id > 0:
        try:
            target = User.objects.get(id=target_id)
        except User.DoesNotExist:
            logger.warning(f'User {request.user.username} attempted to report non-existent user: {target_id}')
            messages.error(request, '用户不存在')
            return redirect('products:product_list')
    
    if target:
        if (isinstance(target, User) and target == request.user):
            logger.warning(f'User {request.user.username} attempted to report themselves')
            messages.error(request, '不能举报自己')
            return redirect('products:product_list')
        if (isinstance(target, Product) and target.seller == request.user):
            logger.warning(f'User {request.user.username} attempted to report their own product: {target_id}')
            messages.error(request, '不能举报自己的商品')
            return redirect('products:product_detail', pk=target_id)
    
    if request.method == 'POST':
        one_minute_ago = timezone.now() - timedelta(minutes=1)
        recent_reports = Report.objects.filter(
            reporter=request.user,
            created_at__gte=one_minute_ago
        ).count()
        
        if recent_reports >= 3:
            logger.warning(f'User {request.user.username} exceeded report rate limit')
            messages.error(request, '提交过于频繁，请稍后再试')
            return render(request, 'campus/report.html', {
                'form': ReportForm(),
                'target_type': target_type,
                'target_id': target_id,
                'target': target,
            })
        
        post_target_type = request.POST.get('target_type', '').strip()
        post_target_id = get_safe_int(request.POST.get('target_id', ''), default=0)
        
        if post_target_type and post_target_type not in valid_target_types:
            logger.warning(f'User {request.user.username} submitted report with invalid type: {post_target_type}')
            messages.error(request, '无效的举报类型')
            return redirect('products:product_list')
        
        reason = request.POST.get('reason', '').strip()
        description = request.POST.get('description', '').strip()
        
        reason = sanitize_text(reason)
        description = sanitize_text(description)
        
        if not reason:
            messages.error(request, '请选择举报原因')
            form = ReportForm(request.POST, request.FILES)
            return render(request, 'campus/report.html', {
                'form': form,
                'target_type': post_target_type,
                'target_id': post_target_id,
                'target': target,
            })
        
        is_valid, error_msg = validate_text_length(description, min_length=10, max_length=1000, field_name='详细描述')
        if not is_valid:
            messages.error(request, error_msg)
            form = ReportForm(request.POST, request.FILES)
            return render(request, 'campus/report.html', {
                'form': form,
                'target_type': post_target_type,
                'target_id': post_target_id,
                'target': target,
            })
        
        evidence = request.FILES.get('evidence')
        if evidence:
            is_valid, error_msg = validate_image_type(evidence)
            if not is_valid:
                messages.error(request, error_msg)
                form = ReportForm(request.POST, request.FILES)
                return render(request, 'campus/report.html', {
                    'form': form,
                    'target_type': post_target_type,
                    'target_id': post_target_id,
                    'target': target,
                })
            
            is_valid, error_msg = validate_file_size(evidence, max_size_mb=5)
            if not is_valid:
                messages.error(request, error_msg)
                form = ReportForm(request.POST, request.FILES)
                return render(request, 'campus/report.html', {
                    'form': form,
                    'target_type': post_target_type,
                    'target_id': post_target_id,
                    'target': target,
                })
        
        try:
            report = Report(
                reporter=request.user,
                type=post_target_type if post_target_type else 'product',
                reason=reason,
                description=description,
                status='pending',
            )
            
            if evidence:
                report.evidence = evidence
            
            if post_target_type == 'product' and post_target_id > 0:
                try:
                    report.product = Product.objects.get(id=post_target_id)
                    report.reported_user = report.product.seller
                except Product.DoesNotExist:
                    logger.warning(f'Product {post_target_id} not found during report submission')
            elif post_target_type == 'user' and post_target_id > 0:
                try:
                    report.reported_user = User.objects.get(id=post_target_id)
                except User.DoesNotExist:
                    logger.warning(f'User {post_target_id} not found during report submission')
            
            if report.reported_user and report.reported_user == request.user:
                logger.warning(f'User {request.user.username} attempted to report themselves')
                messages.error(request, '不能举报自己')
                return redirect('products:product_list')
            
            existing_report = Report.objects.filter(
                reporter=request.user,
                product=report.product,
                reported_user=report.reported_user,
                status__in=['pending', 'processing']
            ).first()
            
            if existing_report:
                logger.info(f'User {request.user.username} submitted duplicate report')
                messages.info(request, '您已提交过相关举报，正在处理中')
                return redirect('campus:my_reports')
            
            report.save()
            
            logger.info(f'User {request.user.username} created report #{report.id}')
            messages.success(request, '举报已提交，我们会尽快处理')
            return redirect('campus:my_reports')
            
        except IntegrityError as e:
            logger.error(f'Integrity error during report creation: {e}')
            messages.error(request, '提交失败，请稍后重试')
        except ValidationError as e:
            logger.error(f'Validation error during report creation: {e}')
            messages.error(request, '数据验证失败')
        except Exception as e:
            logger.error(f'Error during report creation: {e}', exc_info=True)
            messages.error(request, '提交失败，请稍后重试')
        
        form = ReportForm(request.POST, request.FILES)
        return render(request, 'campus/report.html', {
            'form': form,
            'target_type': post_target_type,
            'target_id': post_target_id,
            'target': target,
        })
    
    form = ReportForm()
    return render(request, 'campus/report.html', {
        'form': form,
        'target_type': target_type,
        'target_id': target_id,
        'target': target,
    })

@login_required
def my_reports(request):
    try:
        reports_qs = Report.objects.filter(
            reporter=request.user
        ).select_related(
            'reporter', 'reported_user', 'product', 'handler'
        ).order_by('-created_at')
        
        reports, paginator = paginate_queryset(request, reports_qs, per_page=10)
        
        logger.info(f'User {request.user.username} viewed their reports')
        return render(request, 'campus/my_reports.html', {
            'reports': reports,
            'paginator': paginator,
        })
        
    except Exception as e:
        logger.error(f'Error in my_reports: {e}', exc_info=True)
        messages.error(request, '获取举报记录失败')
        return render(request, 'campus/my_reports.html', {
            'reports': [],
            'paginator': None,
        })

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Campus, PickupPoint, Report
from .forms import ReportForm
from products.models import Product
from users.models import User

def campus_list(request):
    campuses = Campus.objects.filter(is_active=True).prefetch_related('pickup_points')
    return render(request, 'campus/list.html', {'campuses': campuses})

def pickup_points(request, campus_id):
    campus = get_object_or_404(Campus, id=campus_id)
    pickup_points = PickupPoint.objects.filter(campus=campus, is_active=True)
    return render(request, 'campus/pickup_points.html', {'campus': campus, 'pickup_points': pickup_points})

@login_required
def report_create(request):
    if request.method == 'POST':
        form = ReportForm(request.POST, request.FILES)
        if form.is_valid():
            report = form.save(commit=False)
            report.reporter = request.user
            
            target_type = request.POST.get('target_type')
            target_id = request.POST.get('target_id')
            
            if target_type == 'product' and target_id:
                report.product = get_object_or_404(Product, id=target_id)
                report.reported_user = report.product.seller
            elif target_type == 'user' and target_id:
                report.reported_user = get_object_or_404(User, id=target_id)
            
            report.save()
            messages.success(request, '举报已提交，我们会尽快处理')
            return redirect('products:product_list')
    else:
        form = ReportForm()
    
    target_type = request.GET.get('type')
    target_id = request.GET.get('id')
    target = None
    
    if target_type == 'product' and target_id:
        target = get_object_or_404(Product, id=target_id)
    elif target_type == 'user' and target_id:
        target = get_object_or_404(User, id=target_id)
    
    return render(request, 'campus/report.html', {
        'form': form,
        'target_type': target_type,
        'target_id': target_id,
        'target': target,
    })

@login_required
def my_reports(request):
    reports = Report.objects.filter(reporter=request.user).order_by('-created_at')
    return render(request, 'campus/my_reports.html', {'reports': reports})

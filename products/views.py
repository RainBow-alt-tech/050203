from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.core.paginator import Paginator
from .models import Product, Category, ProductComment
from .forms import ProductForm, ProductCommentForm
from transactions.models import Transaction

def product_list(request):
    products = Product.objects.filter(status='active').select_related('seller', 'category')
    
    category_id = request.GET.get('category')
    if category_id:
        products = products.filter(category_id=category_id)
    
    keyword = request.GET.get('keyword')
    if keyword:
        products = products.filter(
            Q(title__icontains=keyword) | Q(description__icontains=keyword)
        )
    
    min_price = request.GET.get('min_price')
    if min_price:
        products = products.filter(price__gte=min_price)
    
    max_price = request.GET.get('max_price')
    if max_price:
        products = products.filter(price__lte=max_price)
    
    product_type = request.GET.get('type')
    if product_type:
        products = products.filter(type=product_type)
    
    sort_by = request.GET.get('sort', '-created_at')
    products = products.order_by(sort_by)
    
    paginator = Paginator(products, 12)
    page = request.GET.get('page')
    products_page = paginator.get_page(page)
    
    categories = Category.objects.filter(parent__isnull=True, is_active=True)
    
    context = {
        'products': products_page,
        'categories': categories,
        'selected_category': category_id,
        'keyword': keyword,
        'min_price': min_price,
        'max_price': max_price,
        'product_type': product_type,
        'sort_by': sort_by,
    }
    return render(request, 'products/list.html', context)

def product_detail(request, pk):
    product = get_object_or_404(Product.objects.select_related('seller', 'category', 'location'), pk=pk)
    
    product.views += 1
    product.save(update_fields=['views'])
    
    comments = ProductComment.objects.filter(product=product, parent__isnull=True).select_related('user')
    comment_form = ProductCommentForm()
    
    is_favorite = False
    if request.user.is_authenticated:
        is_favorite = product.favorited_by.filter(user=request.user).exists()
    
    context = {
        'product': product,
        'comments': comments,
        'comment_form': comment_form,
        'is_favorite': is_favorite,
    }
    return render(request, 'products/detail.html', context)

@login_required
def product_create(request):
    if request.method == 'POST':
        form = ProductForm(request.POST)
        if form.is_valid():
            product = form.save(commit=False)
            product.seller = request.user
            product.status = 'pending'
            product.save()
            messages.success(request, '商品发布成功，等待审核！')
            return redirect('users:my_products')
    else:
        form = ProductForm()
    
    categories = Category.objects.filter(is_active=True)
    return render(request, 'products/create.html', {'form': form, 'categories': categories})

@login_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk, seller=request.user)
    
    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            product = form.save(commit=False)
            product.status = 'pending'
            product.save()
            messages.success(request, '商品更新成功，等待重新审核！')
            return redirect('users:my_products')
    else:
        form = ProductForm(instance=product)
    
    categories = Category.objects.filter(is_active=True)
    return render(request, 'products/edit.html', {'form': form, 'product': product, 'categories': categories})

@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk, seller=request.user)
    product.status = 'offline'
    product.save()
    messages.success(request, '商品已下架')
    return redirect('users:my_products')

@login_required
def comment_create(request, pk):
    product = get_object_or_404(Product, pk=pk)
    
    if request.method == 'POST':
        form = ProductCommentForm(request.POST)
        if form.is_valid():
            comment = form.save(commit=False)
            comment.product = product
            comment.user = request.user
            comment.save()
            messages.success(request, '评论成功！')
    
    return redirect('products:product_detail', pk=pk)

@login_required
def buy_request(request, pk):
    product = get_object_or_404(Product, pk=pk, status='active')
    
    if request.user == product.seller:
        messages.error(request, '不能购买自己的商品')
        return redirect('products:product_detail', pk=pk)
    
    transaction = Transaction.objects.create(
        product=product,
        buyer=request.user,
        seller=product.seller,
        price=product.price,
        status='pending',
        pickup_point=product.location,
    )
    
    messages.success(request, '求购请求已发送，请等待卖家确认')
    return redirect('transactions:transaction_detail', pk=transaction.pk)

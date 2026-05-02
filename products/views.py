from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.db import IntegrityError
from django.core.exceptions import ValidationError
from django.utils import timezone
from datetime import timedelta
import logging

from .models import Product, Category, ProductComment
from .forms import ProductForm, ProductCommentForm
from transactions.models import Transaction
from campus_market.decorators import owner_required
from campus_market.utils import (
    validate_price, validate_text_length, sanitize_text,
    get_safe_int, get_safe_decimal, paginate_queryset
)

logger = logging.getLogger(__name__)

VALID_SORT_FIELDS = ['-created_at', 'created_at', 'price', '-price', '-views', 'views']
VALID_PRODUCT_TYPES = ['sell', 'buy', 'free']
VALID_STATUSES = ['active', 'pending', 'sold', 'offline', 'rejected', 'draft']

def product_list(request):
    try:
        products_qs = Product.objects.filter(
            status='active'
        ).select_related(
            'seller', 'category', 'location'
        ).prefetch_related('images')
        
        category_id = get_safe_int(request.GET.get('category', ''), default=0)
        if category_id > 0:
            try:
                category = Category.objects.get(id=category_id, is_active=True)
                products_qs = products_qs.filter(category=category)
            except Category.DoesNotExist:
                logger.warning(f'Invalid category ID: {category_id}')
        
        keyword = request.GET.get('keyword', '').strip()
        if keyword:
            keyword = sanitize_text(keyword)
            if len(keyword) > 0 and len(keyword) <= 100:
                products_qs = products_qs.filter(
                    Q(title__icontains=keyword) | Q(description__icontains=keyword)
                )
        
        min_price_str = request.GET.get('min_price', '').strip()
        max_price_str = request.GET.get('max_price', '').strip()
        
        if min_price_str:
            min_price = get_safe_decimal(min_price_str, default=None)
            if min_price is not None and min_price >= 0:
                is_valid, _ = validate_price(min_price)
                if is_valid:
                    products_qs = products_qs.filter(price__gte=min_price)
        
        if max_price_str:
            max_price = get_safe_decimal(max_price_str, default=None)
            if max_price is not None and max_price >= 0:
                is_valid, _ = validate_price(max_price)
                if is_valid:
                    products_qs = products_qs.filter(price__lte=max_price)
        
        product_type = request.GET.get('type', '').strip()
        if product_type and product_type in VALID_PRODUCT_TYPES:
            products_qs = products_qs.filter(type=product_type)
        
        sort_by = request.GET.get('sort', '-created_at').strip()
        if sort_by not in VALID_SORT_FIELDS:
            sort_by = '-created_at'
        products_qs = products_qs.order_by(sort_by)
        
        products, paginator = paginate_queryset(request, products_qs, per_page=12)
        
        categories = Category.objects.filter(
            parent__isnull=True, 
            is_active=True
        ).order_by('sort_order')
        
        context = {
            'products': products,
            'categories': categories,
            'selected_category': str(category_id) if category_id > 0 else None,
            'keyword': keyword,
            'min_price': min_price_str,
            'max_price': max_price_str,
            'product_type': product_type,
            'sort_by': sort_by,
            'paginator': paginator,
        }
        
        return render(request, 'products/list.html', context)
        
    except Exception as e:
        logger.error(f'Error in product_list: {e}', exc_info=True)
        messages.error(request, '加载商品列表失败')
        return render(request, 'products/list.html', {
            'products': [],
            'categories': Category.objects.filter(parent__isnull=True, is_active=True),
            'selected_category': None,
            'keyword': '',
            'min_price': '',
            'max_price': '',
            'product_type': '',
            'sort_by': '-created_at',
        })

def product_detail(request, pk):
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的商品ID')
        return redirect('products:product_list')
    
    try:
        product = Product.objects.select_related(
            'seller', 'category', 'location', 'campus'
        ).prefetch_related('images').get(pk=pk)
        
        if product.status not in ['active', 'sold']:
            if not request.user.is_authenticated or (request.user != product.seller and not request.user.is_staff):
                logger.warning(f'User {request.user.username} attempted to access inactive product {pk}')
                messages.error(request, '商品不存在或已下架')
                return redirect('products:product_list')
        
        product.views += 1
        product.save(update_fields=['views'])
        
        comments = ProductComment.objects.filter(
            product=product, 
            parent__isnull=True
        ).select_related('user').order_by('-created_at')
        
        comments, _ = paginate_queryset(request, comments, per_page=20)
        
        comment_form = ProductCommentForm()
        
        is_favorite = False
        if request.user.is_authenticated:
            from users.models import Favorite
            is_favorite = Favorite.objects.filter(
                user=request.user, 
                product=product
            ).exists()
        
        context = {
            'product': product,
            'comments': comments,
            'comment_form': comment_form,
            'is_favorite': is_favorite,
        }
        
        return render(request, 'products/detail.html', context)
        
    except Product.DoesNotExist:
        logger.warning(f'Product not found: {pk}')
        messages.error(request, '商品不存在')
        return redirect('products:product_list')
    except Exception as e:
        logger.error(f'Error in product_detail: {e}', exc_info=True)
        messages.error(request, '加载商品详情失败')
        return redirect('products:product_list')

@login_required
def product_create(request):
    if request.method == 'POST':
        one_minute_ago = timezone.now() - timedelta(minutes=1)
        recent_products = Product.objects.filter(
            seller=request.user,
            created_at__gte=one_minute_ago
        ).count()
        
        if recent_products >= 5:
            logger.warning(f'User {request.user.username} exceeded product creation rate limit')
            messages.error(request, '发布过于频繁，请稍后再试')
            return redirect('users:my_products')
        
        form = ProductForm(request.POST, request.FILES)
        
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        price_str = request.POST.get('price', '').strip()
        product_type = request.POST.get('type', 'sell').strip()
        
        title = sanitize_text(title)
        description = sanitize_text(description)
        
        is_valid, error_msg = validate_text_length(title, min_length=5, max_length=100, field_name='商品标题')
        if not is_valid:
            messages.error(request, error_msg)
            categories = Category.objects.filter(is_active=True).order_by('sort_order')
            return render(request, 'products/create.html', {'form': form, 'categories': categories})
        
        is_valid, error_msg = validate_text_length(description, min_length=10, max_length=2000, field_name='商品描述')
        if not is_valid:
            messages.error(request, error_msg)
            categories = Category.objects.filter(is_active=True).order_by('sort_order')
            return render(request, 'products/create.html', {'form': form, 'categories': categories})
        
        if product_type not in VALID_PRODUCT_TYPES:
            product_type = 'sell'
        
        if product_type != 'free':
            if not price_str:
                messages.error(request, '请输入价格')
                categories = Category.objects.filter(is_active=True).order_by('sort_order')
                return render(request, 'products/create.html', {'form': form, 'categories': categories})
            
            price = get_safe_decimal(price_str, default=None)
            if price is None:
                messages.error(request, '无效的价格格式')
                categories = Category.objects.filter(is_active=True).order_by('sort_order')
                return render(request, 'products/create.html', {'form': form, 'categories': categories})
            
            is_valid, error_msg = validate_price(price)
            if not is_valid:
                messages.error(request, error_msg)
                categories = Category.objects.filter(is_active=True).order_by('sort_order')
                return render(request, 'products/create.html', {'form': form, 'categories': categories})
        
        try:
            product = form.save(commit=False)
            product.seller = request.user
            product.status = 'pending'
            product.type = product_type
            product.title = title
            product.description = description
            product.save()
            
            logger.info(f'User {request.user.username} created product {product.id}')
            messages.success(request, '商品发布成功，等待审核！')
            return redirect('users:my_products')
            
        except IntegrityError as e:
            logger.error(f'Integrity error during product creation: {e}')
            messages.error(request, '发布失败，请稍后重试')
        except ValidationError as e:
            logger.error(f'Validation error during product creation: {e}')
            messages.error(request, '数据验证失败')
        except Exception as e:
            logger.error(f'Error during product creation: {e}', exc_info=True)
            messages.error(request, '发布失败，请稍后重试')
    
    else:
        form = ProductForm()
    
    categories = Category.objects.filter(is_active=True).order_by('sort_order')
    return render(request, 'products/create.html', {'form': form, 'categories': categories})

@login_required
@owner_required(Product, owner_field='seller')
def product_edit(request, pk):
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的商品ID')
        return redirect('users:my_products')
    
    try:
        product = Product.objects.get(pk=pk, seller=request.user)
    except Product.DoesNotExist:
        logger.warning(f'User {request.user.username} attempted to edit non-existent product {pk}')
        messages.error(request, '商品不存在')
        return redirect('users:my_products')
    
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        price_str = request.POST.get('price', '').strip()
        product_type = request.POST.get('type', 'sell').strip()
        
        title = sanitize_text(title)
        description = sanitize_text(description)
        
        is_valid, error_msg = validate_text_length(title, min_length=5, max_length=100, field_name='商品标题')
        if not is_valid:
            messages.error(request, error_msg)
            categories = Category.objects.filter(is_active=True).order_by('sort_order')
            return render(request, 'products/edit.html', {'form': form, 'product': product, 'categories': categories})
        
        is_valid, error_msg = validate_text_length(description, min_length=10, max_length=2000, field_name='商品描述')
        if not is_valid:
            messages.error(request, error_msg)
            categories = Category.objects.filter(is_active=True).order_by('sort_order')
            return render(request, 'products/edit.html', {'form': form, 'product': product, 'categories': categories})
        
        if product_type not in VALID_PRODUCT_TYPES:
            product_type = 'sell'
        
        if product_type != 'free':
            if not price_str:
                messages.error(request, '请输入价格')
                categories = Category.objects.filter(is_active=True).order_by('sort_order')
                return render(request, 'products/edit.html', {'form': form, 'product': product, 'categories': categories})
            
            price = get_safe_decimal(price_str, default=None)
            if price is None:
                messages.error(request, '无效的价格格式')
                categories = Category.objects.filter(is_active=True).order_by('sort_order')
                return render(request, 'products/edit.html', {'form': form, 'product': product, 'categories': categories})
            
            is_valid, error_msg = validate_price(price)
            if not is_valid:
                messages.error(request, error_msg)
                categories = Category.objects.filter(is_active=True).order_by('sort_order')
                return render(request, 'products/edit.html', {'form': form, 'product': product, 'categories': categories})
        
        try:
            product = form.save(commit=False)
            product.status = 'pending'
            product.type = product_type
            product.title = title
            product.description = description
            product.save()
            
            logger.info(f'User {request.user.username} updated product {product.id}')
            messages.success(request, '商品更新成功，等待重新审核！')
            return redirect('users:my_products')
            
        except Exception as e:
            logger.error(f'Error during product edit: {e}', exc_info=True)
            messages.error(request, '更新失败，请稍后重试')
    
    else:
        form = ProductForm(instance=product)
    
    categories = Category.objects.filter(is_active=True).order_by('sort_order')
    return render(request, 'products/edit.html', {'form': form, 'product': product, 'categories': categories})

@login_required
@owner_required(Product, owner_field='seller')
def product_delete(request, pk):
    if request.method != 'POST':
        messages.error(request, '无效的请求方法')
        return redirect('users:my_products')
    
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的商品ID')
        return redirect('users:my_products')
    
    try:
        product = Product.objects.get(pk=pk, seller=request.user)
        
        if product.status == 'sold':
            messages.error(request, '已售出的商品不能下架')
            return redirect('users:my_products')
        
        product.status = 'offline'
        product.save(update_fields=['status'])
        
        logger.info(f'User {request.user.username} took offline product {product.id}')
        messages.success(request, '商品已下架')
        
    except Product.DoesNotExist:
        logger.warning(f'User {request.user.username} attempted to delete non-existent product {pk}')
        messages.error(request, '商品不存在')
    except Exception as e:
        logger.error(f'Error during product deletion: {e}', exc_info=True)
        messages.error(request, '操作失败，请稍后重试')
    
    return redirect('users:my_products')

@login_required
def comment_create(request, pk):
    if request.method != 'POST':
        return redirect('products:product_detail', pk=pk)
    
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的商品ID')
        return redirect('products:product_list')
    
    try:
        product = Product.objects.get(pk=pk, status='active')
    except Product.DoesNotExist:
        messages.error(request, '商品不存在或已下架')
        return redirect('products:product_list')
    
    one_minute_ago = timezone.now() - timedelta(minutes=1)
    recent_comments = ProductComment.objects.filter(
        user=request.user,
        created_at__gte=one_minute_ago
    ).count()
    
    if recent_comments >= 5:
        logger.warning(f'User {request.user.username} exceeded comment rate limit')
        messages.error(request, '评论过于频繁，请稍后再试')
        return redirect('products:product_detail', pk=pk)
    
    content = request.POST.get('content', '').strip()
    content = sanitize_text(content)
    
    is_valid, error_msg = validate_text_length(content, min_length=2, max_length=500, field_name='评论内容')
    if not is_valid:
        messages.error(request, error_msg)
        return redirect('products:product_detail', pk=pk)
    
    try:
        is_anonymous = request.POST.get('is_anonymous') == 'on'
        
        ProductComment.objects.create(
            product=product,
            user=request.user,
            content=content,
            is_anonymous=is_anonymous,
        )
        
        logger.info(f'User {request.user.username} commented on product {pk}')
        messages.success(request, '评论成功！')
        
    except Exception as e:
        logger.error(f'Error during comment creation: {e}', exc_info=True)
        messages.error(request, '评论失败，请稍后重试')
    
    return redirect('products:product_detail', pk=pk)

@login_required
def buy_request(request, pk):
    if request.method != 'POST':
        return redirect('products:product_detail', pk=pk)
    
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的商品ID')
        return redirect('products:product_list')
    
    try:
        product = Product.objects.get(pk=pk, status='active', type='sell')
    except Product.DoesNotExist:
        logger.warning(f'User {request.user.username} attempted to buy non-existent/inactive product {pk}')
        messages.error(request, '商品不存在或已下架')
        return redirect('products:product_list')
    
    if request.user == product.seller:
        logger.warning(f'User {request.user.username} attempted to buy their own product {pk}')
        messages.error(request, '不能购买自己的商品')
        return redirect('products:product_detail', pk=pk)
    
    existing_pending = Transaction.objects.filter(
        product=product,
        buyer=request.user,
        status__in=['pending', 'confirmed', 'in_progress']
    ).exists()
    
    if existing_pending:
        messages.error(request, '您已有进行中的交易请求')
        return redirect('transactions:transaction_list')
    
    try:
        transaction = Transaction.objects.create(
            product=product,
            buyer=request.user,
            seller=product.seller,
            price=product.price,
            status='pending',
            pickup_point=product.location,
        )
        
        logger.info(f'User {request.user.username} created transaction {transaction.id} for product {pk}')
        messages.success(request, '求购请求已发送，请等待卖家确认')
        return redirect('transactions:transaction_detail', pk=transaction.pk)
        
    except IntegrityError as e:
        logger.error(f'Integrity error during transaction creation: {e}')
        messages.error(request, '创建交易失败，请稍后重试')
    except Exception as e:
        logger.error(f'Error during transaction creation: {e}', exc_info=True)
        messages.error(request, '创建交易失败，请稍后重试')
    
    return redirect('products:product_detail', pk=pk)

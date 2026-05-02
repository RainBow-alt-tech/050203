from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.hashers import check_password
from django.db import IntegrityError
from django.utils import timezone
from datetime import timedelta
from django.core.cache import cache
import logging
import re

from .forms import UserRegisterForm, UserLoginForm, UserProfileForm
from .models import User, Favorite, CreditRecord
from products.models import Product
from campus_market.utils import (
    validate_text_length, validate_phone, validate_student_id,
    validate_file_size, validate_image_type, sanitize_text,
    get_safe_int, paginate_queryset
)

logger = logging.getLogger(__name__)

MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_MINUTES = 30
MAX_REGISTRATIONS_PER_HOUR = 5
MIN_PASSWORD_LENGTH = 6

def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip

def check_rate_limit(key, max_attempts, window_minutes):
    cache_key = f'rate_limit:{key}'
    attempts = cache.get(cache_key, 0)
    
    if attempts >= max_attempts:
        return False
    
    cache.set(cache_key, attempts + 1, window_minutes * 60)
    return True

def validate_password_strength(password):
    if len(password) < MIN_PASSWORD_LENGTH:
        return False, f'密码长度至少为 {MIN_PASSWORD_LENGTH} 位'
    
    if not re.search(r'[A-Za-z]', password):
        return False, '密码必须包含至少一个字母'
    
    if not re.search(r'[0-9]', password):
        return False, '密码必须包含至少一个数字'
    
    return True, None

def register(request):
    if request.user.is_authenticated:
        logger.info(f'Authenticated user {request.user.username} attempted to access registration page')
        return redirect('products:product_list')
    
    if request.method == 'POST':
        client_ip = get_client_ip(request)
        
        if not check_rate_limit(f'register:{client_ip}', MAX_REGISTRATIONS_PER_HOUR, 60):
            logger.warning(f'IP {client_ip} exceeded registration rate limit')
            messages.error(request, '注册过于频繁，请稍后再试')
            return render(request, 'users/register.html', {'form': UserRegisterForm()})
        
        form = UserRegisterForm(request.POST)
        
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        student_id = request.POST.get('student_id', '').strip()
        password1 = request.POST.get('password1', '')
        password2 = request.POST.get('password2', '')
        
        username = sanitize_text(username)
        email = sanitize_text(email)
        phone = sanitize_text(phone)
        student_id = sanitize_text(student_id)
        
        is_valid, error_msg = validate_text_length(username, min_length=3, max_length=150, field_name='用户名')
        if not is_valid:
            messages.error(request, error_msg)
            return render(request, 'users/register.html', {'form': form})
        
        if not re.match(r'^[a-zA-Z0-9_]+$', username):
            messages.error(request, '用户名只能包含字母、数字和下划线')
            return render(request, 'users/register.html', {'form': form})
        
        if phone:
            is_valid, error_msg = validate_phone(phone)
            if not is_valid:
                messages.error(request, error_msg)
                return render(request, 'users/register.html', {'form': form})
        
        if student_id:
            is_valid, error_msg = validate_student_id(student_id)
            if not is_valid:
                messages.error(request, error_msg)
                return render(request, 'users/register.html', {'form': form})
        
        if password1 != password2:
            messages.error(request, '两次输入的密码不一致')
            return render(request, 'users/register.html', {'form': form})
        
        is_valid, error_msg = validate_password_strength(password1)
        if not is_valid:
            messages.error(request, error_msg)
            return render(request, 'users/register.html', {'form': form})
        
        if form.is_valid():
            try:
                user = form.save(commit=False)
                user.email = email
                if phone:
                    user.phone = phone
                if student_id:
                    user.student_id = student_id
                user.save()
                
                login(request, user)
                
                logger.info(f'User {user.username} registered successfully from IP {client_ip}')
                messages.success(request, '注册成功！')
                return redirect('products:product_list')
                
            except IntegrityError as e:
                logger.error(f'Integrity error during registration: {e}')
                messages.error(request, '用户名或邮箱已被注册')
            except Exception as e:
                logger.error(f'Error during registration: {e}', exc_info=True)
                messages.error(request, '注册失败，请稍后重试')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f'{field}: {error}')
    
    else:
        form = UserRegisterForm()
    
    return render(request, 'users/register.html', {'form': form})

def user_login(request):
    if request.user.is_authenticated:
        logger.info(f'Authenticated user {request.user.username} attempted to access login page')
        return redirect('products:product_list')
    
    if request.method == 'POST':
        client_ip = get_client_ip(request)
        
        lockout_key = f'login_lockout:{client_ip}'
        if cache.get(lockout_key):
            logger.warning(f'IP {client_ip} is locked out from login')
            messages.error(request, f'登录尝试次数过多，请 {LOGIN_LOCKOUT_MINUTES} 分钟后再试')
            return render(request, 'users/login.html', {'form': UserLoginForm()})
        
        attempts_key = f'login_attempts:{client_ip}'
        attempts = cache.get(attempts_key, 0)
        
        if attempts >= MAX_LOGIN_ATTEMPTS:
            cache.set(lockout_key, True, LOGIN_LOCKOUT_MINUTES * 60)
            cache.delete(attempts_key)
            logger.warning(f'IP {client_ip} reached max login attempts, locked out')
            messages.error(request, f'登录尝试次数过多，请 {LOGIN_LOCKOUT_MINUTES} 分钟后再试')
            return render(request, 'users/login.html', {'form': UserLoginForm()})
        
        form = UserLoginForm(request, data=request.POST)
        
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        
        username = sanitize_text(username)
        
        if not username:
            messages.error(request, '请输入用户名')
            return render(request, 'users/login.html', {'form': form})
        
        if not password:
            messages.error(request, '请输入密码')
            return render(request, 'users/login.html', {'form': form})
        
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            cache.delete(attempts_key)
            
            logger.info(f'User {username} logged in successfully from IP {client_ip}')
            messages.success(request, '登录成功！')
            
            next_url = request.GET.get('next', 'products:product_list')
            return redirect(next_url)
        else:
            attempts += 1
            cache.set(attempts_key, attempts, 60 * 60)
            
            remaining = MAX_LOGIN_ATTEMPTS - attempts
            logger.warning(f'Failed login attempt for username {username} from IP {client_ip}. Remaining attempts: {remaining}')
            
            if remaining > 0:
                messages.error(request, f'用户名或密码错误，还剩 {remaining} 次尝试机会')
            else:
                messages.error(request, f'登录尝试次数过多，请 {LOGIN_LOCKOUT_MINUTES} 分钟后再试')
    
    else:
        form = UserLoginForm()
    
    return render(request, 'users/login.html', {'form': form})

def user_logout(request):
    if request.user.is_authenticated:
        logger.info(f'User {request.user.username} logged out')
    logout(request)
    messages.success(request, '已退出登录')
    return redirect('products:product_list')

@login_required
def profile(request):
    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=request.user)
        
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        student_id = request.POST.get('student_id', '').strip()
        
        email = sanitize_text(email)
        phone = sanitize_text(phone)
        student_id = sanitize_text(student_id)
        
        if phone:
            is_valid, error_msg = validate_phone(phone)
            if not is_valid:
                messages.error(request, error_msg)
                return render(request, 'users/profile.html', {'form': form})
        
        if student_id:
            is_valid, error_msg = validate_student_id(student_id)
            if not is_valid:
                messages.error(request, error_msg)
                return render(request, 'users/profile.html', {'form': form})
        
        if 'avatar' in request.FILES:
            avatar = request.FILES['avatar']
            is_valid, error_msg = validate_image_type(avatar)
            if not is_valid:
                messages.error(request, error_msg)
                return render(request, 'users/profile.html', {'form': form})
            
            is_valid, error_msg = validate_file_size(avatar, max_size_mb=2)
            if not is_valid:
                messages.error(request, error_msg)
                return render(request, 'users/profile.html', {'form': form})
        
        if form.is_valid():
            try:
                user = form.save(commit=False)
                user.email = email
                if phone:
                    user.phone = phone
                if student_id:
                    user.student_id = student_id
                user.save()
                
                logger.info(f'User {request.user.username} updated their profile')
                messages.success(request, '个人信息更新成功！')
                return redirect('users:profile')
                
            except IntegrityError as e:
                logger.error(f'Integrity error during profile update: {e}')
                messages.error(request, '邮箱或手机号已被使用')
            except Exception as e:
                logger.error(f'Error during profile update: {e}', exc_info=True)
                messages.error(request, '更新失败，请稍后重试')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f'{field}: {error}')
    
    else:
        form = UserProfileForm(instance=request.user)
    
    return render(request, 'users/profile.html', {'form': form})

@login_required
def favorite_list(request):
    try:
        favorites_qs = Favorite.objects.filter(
            user=request.user
        ).select_related(
            'product', 'product__seller', 'product__category'
        ).prefetch_related(
            'product__images'
        ).order_by('-created_at')
        
        favorites, paginator = paginate_queryset(request, favorites_qs, per_page=12)
        
        logger.info(f'User {request.user.username} viewed their favorites')
        
        return render(request, 'users/favorites.html', {
            'favorites': favorites,
            'paginator': paginator,
        })
        
    except Exception as e:
        logger.error(f'Error in favorite_list: {e}', exc_info=True)
        messages.error(request, '加载收藏列表失败')
        return render(request, 'users/favorites.html', {
            'favorites': [],
            'paginator': None,
        })

@login_required
def favorite_add(request, product_id):
    product_id = get_safe_int(product_id, default=0)
    if product_id == 0:
        messages.error(request, '无效的商品ID')
        return redirect('products:product_list')
    
    if request.method != 'POST':
        return redirect('products:product_detail', pk=product_id)
    
    try:
        product = Product.objects.get(id=product_id, status='active')
        
        if product.seller == request.user:
            logger.warning(f'User {request.user.username} attempted to favorite their own product {product_id}')
            messages.error(request, '不能收藏自己的商品')
            return redirect('products:product_detail', pk=product_id)
        
        favorite, created = Favorite.objects.get_or_create(
            user=request.user, 
            product=product
        )
        
        if created:
            logger.info(f'User {request.user.username} added product {product_id} to favorites')
            messages.success(request, '已添加到收藏')
        else:
            messages.info(request, '该商品已在收藏列表中')
        
    except Product.DoesNotExist:
        logger.warning(f'Product not found for favorite: {product_id}')
        messages.error(request, '商品不存在或已下架')
    except IntegrityError as e:
        logger.error(f'Integrity error during favorite add: {e}')
        messages.error(request, '操作失败，请稍后重试')
    except Exception as e:
        logger.error(f'Error during favorite add: {e}', exc_info=True)
        messages.error(request, '操作失败，请稍后重试')
    
    return redirect('products:product_detail', pk=product_id)

@login_required
def favorite_remove(request, product_id):
    product_id = get_safe_int(product_id, default=0)
    if product_id == 0:
        messages.error(request, '无效的商品ID')
        return redirect('users:favorite_list')
    
    if request.method != 'POST':
        return redirect('users:favorite_list')
    
    try:
        product = Product.objects.get(id=product_id)
        
        deleted_count, _ = Favorite.objects.filter(
            user=request.user, 
            product=product
        ).delete()
        
        if deleted_count > 0:
            logger.info(f'User {request.user.username} removed product {product_id} from favorites')
            messages.success(request, '已从收藏中移除')
        else:
            messages.info(request, '该商品不在收藏列表中')
        
    except Product.DoesNotExist:
        logger.warning(f'Product not found for favorite remove: {product_id}')
        messages.error(request, '商品不存在')
    except Exception as e:
        logger.error(f'Error during favorite remove: {e}', exc_info=True)
        messages.error(request, '操作失败，请稍后重试')
    
    return redirect('users:favorite_list')

@login_required
def credit_records(request):
    try:
        records_qs = CreditRecord.objects.filter(
            user=request.user
        ).order_by('-created_at')
        
        records, paginator = paginate_queryset(request, records_qs, per_page=20)
        
        logger.info(f'User {request.user.username} viewed their credit records')
        
        return render(request, 'users/credit.html', {
            'records': records,
            'user': request.user,
            'paginator': paginator,
        })
        
    except Exception as e:
        logger.error(f'Error in credit_records: {e}', exc_info=True)
        messages.error(request, '加载信用记录失败')
        return render(request, 'users/credit.html', {
            'records': [],
            'user': request.user,
            'paginator': None,
        })

@login_required
def my_products(request):
    try:
        products_qs = Product.objects.filter(
            seller=request.user
        ).select_related(
            'category', 'location'
        ).prefetch_related(
            'images'
        ).order_by('-created_at')
        
        products, paginator = paginate_queryset(request, products_qs, per_page=12)
        
        logger.info(f'User {request.user.username} viewed their products')
        
        return render(request, 'users/my_products.html', {
            'products': products,
            'paginator': paginator,
        })
        
    except Exception as e:
        logger.error(f'Error in my_products: {e}', exc_info=True)
        messages.error(request, '加载商品列表失败')
        return render(request, 'users/my_products.html', {
            'products': [],
            'paginator': None,
        })

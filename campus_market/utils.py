from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone
from decimal import Decimal, InvalidOperation
import logging
import re

logger = logging.getLogger(__name__)

def validate_price(value, min_value=0, max_value=1000000):
    try:
        price = Decimal(str(value))
        if price < Decimal(str(min_value)):
            return False, f'价格不能小于 {min_value}'
        if price > Decimal(str(max_value)):
            return False, f'价格不能超过 {max_value}'
        if price.as_tuple().exponent < -2:
            return False, '价格最多只能有两位小数'
        return True, None
    except (InvalidOperation, ValueError):
        return False, '无效的价格格式'

def validate_phone(phone):
    if not phone:
        return True, None
    pattern = r'^1[3-9]\d{9}$'
    if re.match(pattern, phone):
        return True, None
    return False, '请输入有效的手机号'

def validate_student_id(student_id):
    if not student_id:
        return True, None
    if len(student_id) < 4 or len(student_id) > 20:
        return False, '学号长度应在4-20位之间'
    if not re.match(r'^[a-zA-Z0-9]+$', student_id):
        return False, '学号只能包含字母和数字'
    return True, None

def validate_text_length(text, min_length=0, max_length=1000, field_name='内容'):
    if not text and min_length > 0:
        return False, f'{field_name}不能为空'
    if text and len(text) > max_length:
        return False, f'{field_name}不能超过{max_length}个字符'
    return True, None

def validate_file_size(file, max_size_mb=5):
    if not file:
        return True, None
    max_size_bytes = max_size_mb * 1024 * 1024
    if file.size > max_size_bytes:
        return False, f'文件大小不能超过{max_size_mb}MB'
    return True, None

def validate_image_type(file):
    if not file:
        return True, None
    allowed_types = ['image/jpeg', 'image/png', 'image/jpg', 'image/gif']
    if file.content_type not in allowed_types:
        return False, '只支持 JPEG、PNG、GIF 格式的图片'
    return True, None

def sanitize_text(text):
    if not text:
        return text
    dangerous_patterns = [
        (r'<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>', ''),
        (r'javascript:', ''),
        (r'on\w+\s*=', ''),
    ]
    result = text
    for pattern, replacement in dangerous_patterns:
        result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
    return result

def get_safe_int(value, default=0, min_value=None, max_value=None):
    try:
        result = int(value)
        if min_value is not None and result < min_value:
            return default
        if max_value is not None and result > max_value:
            return default
        return result
    except (TypeError, ValueError):
        return default

def get_safe_decimal(value, default=Decimal('0')):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default

def log_audit_action(user, action, target_type, target_id, target_name='', reason=''):
    from management.models import AuditLog
    try:
        AuditLog.objects.create(
            admin=user,
            action=action,
            target_type=target_type,
            target_id=target_id,
            target_name=target_name,
            reason=reason,
        )
    except Exception as e:
        logger.error(f'Failed to create audit log: {e}')

def is_duplicate_submission(request, key_prefix='form', timeout_seconds=60):
    from django.core.cache import cache
    
    if not request.user.is_authenticated:
        return False
    
    form_token = request.POST.get('form_token', '')
    if not form_token:
        return False
    
    cache_key = f'{key_prefix}:{request.user.id}:{form_token}'
    
    if cache.get(cache_key):
        return True
    
    cache.set(cache_key, True, timeout_seconds)
    return False

def paginate_queryset(request, queryset, per_page=12):
    from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
    
    page = request.GET.get('page', 1)
    paginator = Paginator(queryset, per_page)
    
    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)
    
    return page_obj, paginator

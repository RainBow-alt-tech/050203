from django.shortcuts import redirect
from django.contrib import messages
from functools import wraps
from django.http import HttpResponseForbidden, JsonResponse
import logging

logger = logging.getLogger(__name__)

def admin_required(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, '请先登录')
            return redirect('users:login')
        
        if not (request.user.is_staff or request.user.is_superuser):
            logger.warning(f'Non-admin user {request.user.username} attempted to access admin view: {request.path}')
            messages.error(request, '您没有权限访问此页面')
            return redirect('products:product_list')
        
        return view_func(request, *args, **kwargs)
    return _wrapped_view

def owner_required(model_class, owner_field='seller'):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                messages.warning(request, '请先登录')
                return redirect('users:login')
            
            pk = kwargs.get('pk') or kwargs.get('product_id') or kwargs.get('transaction_pk')
            if not pk:
                logger.error(f'No PK provided for owner check: {request.path}')
                return HttpResponseForbidden('Invalid request')
            
            try:
                instance = model_class.objects.get(pk=pk)
            except model_class.DoesNotExist:
                logger.warning(f'Resource not found: {model_class.__name__} pk={pk}')
                messages.error(request, '资源不存在')
                return redirect('products:product_list')
            
            owner = getattr(instance, owner_field, None)
            
            if owner is None:
                if hasattr(instance, 'buyer') and instance.buyer == request.user:
                    pass
                elif hasattr(instance, 'seller') and instance.seller == request.user:
                    pass
                else:
                    logger.warning(f'User {request.user.username} attempted to access {model_class.__name__} pk={pk} without permission')
                    return HttpResponseForbidden('您没有权限操作此资源')
            elif owner != request.user:
                if model_class.__name__ == 'Transaction' and instance.buyer == request.user:
                    pass
                else:
                    logger.warning(f'User {request.user.username} attempted to access {model_class.__name__} pk={pk} without permission')
                    return HttpResponseForbidden('您没有权限操作此资源')
            
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator

def ajax_required(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest':
            if request.method == 'GET':
                return redirect('products:product_list')
            return JsonResponse({'error': 'Invalid request'}, status=400)
        return view_func(request, *args, **kwargs)
    return _wrapped_view

def transaction_participant_required(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        from transactions.models import Transaction
        
        if not request.user.is_authenticated:
            messages.warning(request, '请先登录')
            return redirect('users:login')
        
        pk = kwargs.get('pk')
        if not pk:
            return HttpResponseForbidden('Invalid request')
        
        try:
            transaction = Transaction.objects.get(pk=pk)
        except Transaction.DoesNotExist:
            messages.error(request, '交易不存在')
            return redirect('transactions:transaction_list')
        
        if request.user != transaction.buyer and request.user != transaction.seller:
            logger.warning(f'User {request.user.username} attempted to access transaction pk={pk} without being a participant')
            return HttpResponseForbidden('您没有权限查看此交易')
        
        return view_func(request, *args, **kwargs)
    return _wrapped_view

def conversation_participant_required(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        from messaging.models import Conversation
        
        if not request.user.is_authenticated:
            messages.warning(request, '请先登录')
            return redirect('users:login')
        
        pk = kwargs.get('pk')
        if not pk:
            return HttpResponseForbidden('Invalid request')
        
        try:
            conversation = Conversation.objects.get(pk=pk)
        except Conversation.DoesNotExist:
            messages.error(request, '对话不存在')
            return redirect('messaging:conversation_list')
        
        if not conversation.participants.filter(id=request.user.id).exists():
            logger.warning(f'User {request.user.username} attempted to access conversation pk={pk} without being a participant')
            return HttpResponseForbidden('您没有权限查看此对话')
        
        return view_func(request, *args, **kwargs)
    return _wrapped_view

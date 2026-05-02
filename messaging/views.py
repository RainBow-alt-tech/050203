from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Max
from django.db import IntegrityError
from django.utils import timezone
from datetime import timedelta
import logging

from .models import Conversation, Message
from .forms import MessageForm
from users.models import User
from products.models import Product
from campus_market.decorators import conversation_participant_required
from campus_market.utils import (
    validate_text_length, sanitize_text, get_safe_int, paginate_queryset
)

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 1000
MIN_MESSAGE_LENGTH = 1
MAX_MESSAGES_PER_MINUTE = 10

@login_required
def conversation_list(request):
    try:
        conversations_qs = Conversation.objects.filter(
            participants=request.user
        ).annotate(
            last_message_time=Max('messages__created_at')
        ).order_by('-last_message_time')
        
        conversations, paginator = paginate_queryset(request, conversations_qs, per_page=20)
        
        conversations_with_info = []
        for conv in conversations:
            other_user = conv.participants.exclude(id=request.user.id).first()
            last_message = conv.messages.order_by('-created_at').first()
            unread_count = conv.messages.filter(
                is_read=False
            ).exclude(sender=request.user).count()
            
            conversations_with_info.append({
                'conversation': conv,
                'other_user': other_user,
                'last_message': last_message,
                'unread_count': unread_count,
            })
        
        logger.info(f'User {request.user.username} viewed their conversation list')
        
        return render(request, 'messaging/list.html', {
            'conversations': conversations_with_info,
            'paginator': paginator,
        })
        
    except Exception as e:
        logger.error(f'Error in conversation_list: {e}', exc_info=True)
        messages.error(request, '加载消息列表失败')
        return render(request, 'messaging/list.html', {
            'conversations': [],
            'paginator': None,
        })

@login_required
@conversation_participant_required
def conversation_detail(request, pk):
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的对话ID')
        return redirect('messaging:conversation_list')
    
    try:
        conversation = Conversation.objects.select_related(
            'product'
        ).prefetch_related('participants').get(pk=pk)
        
        if not conversation.participants.filter(id=request.user.id).exists():
            logger.warning(f'User {request.user.username} attempted to access conversation {pk} without permission')
            messages.error(request, '无权查看此对话')
            return redirect('messaging:conversation_list')
        
        messages_qs = Message.objects.filter(
            conversation=conversation
        ).select_related('sender').order_by('created_at')
        
        unread_messages = messages_qs.filter(
            is_read=False
        ).exclude(sender=request.user)
        
        if unread_messages.exists():
            unread_messages.update(is_read=True)
            logger.info(f'User {request.user.username} marked messages as read in conversation {pk}')
        
        messages_list, paginator = paginate_queryset(request, messages_qs, per_page=50)
        
        other_user = conversation.participants.exclude(id=request.user.id).first()
        
        if request.method == 'POST':
            one_minute_ago = timezone.now() - timedelta(minutes=1)
            recent_count = Message.objects.filter(
                sender=request.user,
                created_at__gte=one_minute_ago
            ).count()
            
            if recent_count >= MAX_MESSAGES_PER_MINUTE:
                logger.warning(f'User {request.user.username} exceeded message rate limit')
                messages.error(request, '发送消息过于频繁，请稍后再试')
                return render(request, 'messaging/detail.html', {
                    'conversation': conversation,
                    'messages': messages_list,
                    'other_user': other_user,
                    'form': MessageForm(),
                    'paginator': paginator,
                })
            
            content = request.POST.get('content', '').strip()
            content = sanitize_text(content)
            
            is_valid, error_msg = validate_text_length(
                content, 
                min_length=MIN_MESSAGE_LENGTH, 
                max_length=MAX_MESSAGE_LENGTH, 
                field_name='消息内容'
            )
            
            if not is_valid:
                messages.error(request, error_msg)
                return render(request, 'messaging/detail.html', {
                    'conversation': conversation,
                    'messages': messages_list,
                    'other_user': other_user,
                    'form': MessageForm(),
                    'paginator': paginator,
                })
            
            try:
                message = Message.objects.create(
                    conversation=conversation,
                    sender=request.user,
                    content=content,
                    is_read=False,
                )
                
                logger.info(f'User {request.user.username} sent message {message.id} in conversation {pk}')
                
            except IntegrityError as e:
                logger.error(f'Integrity error during message creation: {e}')
                messages.error(request, '发送失败，请稍后重试')
            except Exception as e:
                logger.error(f'Error during message creation: {e}', exc_info=True)
                messages.error(request, '发送失败，请稍后重试')
            
            return redirect('messaging:conversation_detail', pk=pk)
        
        else:
            form = MessageForm()
        
        context = {
            'conversation': conversation,
            'messages': messages_list,
            'other_user': other_user,
            'form': form,
            'paginator': paginator,
        }
        
        return render(request, 'messaging/detail.html', context)
        
    except Conversation.DoesNotExist:
        logger.warning(f'Conversation not found: {pk}')
        messages.error(request, '对话不存在')
        return redirect('messaging:conversation_list')
    except Exception as e:
        logger.error(f'Error in conversation_detail: {e}', exc_info=True)
        messages.error(request, '加载对话详情失败')
        return redirect('messaging:conversation_list')

@login_required
def conversation_start(request, user_id, product_id=None):
    user_id = get_safe_int(user_id, default=0)
    if user_id == 0:
        messages.error(request, '无效的用户ID')
        return redirect('messaging:conversation_list')
    
    product_id_safe = None
    if product_id:
        product_id_safe = get_safe_int(product_id, default=0)
        if product_id_safe == 0:
            messages.error(request, '无效的商品ID')
            return redirect('messaging:conversation_list')
    
    try:
        target_user = User.objects.get(id=user_id)
        
        if target_user == request.user:
            logger.warning(f'User {request.user.username} attempted to start conversation with themselves')
            messages.error(request, '不能给自己发消息')
            return redirect('messaging:conversation_list')
        
        product = None
        if product_id_safe and product_id_safe > 0:
            try:
                product = Product.objects.get(id=product_id_safe, status='active')
            except Product.DoesNotExist:
                logger.warning(f'Product not found for conversation: {product_id_safe}')
                messages.error(request, '商品不存在或已下架')
                return redirect('messaging:conversation_list')
        
        existing = Conversation.objects.filter(
            participants=request.user
        ).filter(
            participants=target_user
        )
        
        if product:
            existing = existing.filter(product=product)
        
        existing = existing.first()
        
        if existing:
            logger.info(f'User {request.user.username} redirected to existing conversation {existing.id}')
            return redirect('messaging:conversation_detail', pk=existing.pk)
        
        conversation = Conversation.objects.create(product=product)
        conversation.participants.add(request.user, target_user)
        
        logger.info(f'User {request.user.username} created conversation {conversation.id} with user {target_user.id}')
        messages.success(request, '对话已创建')
        return redirect('messaging:conversation_detail', pk=conversation.pk)
        
    except User.DoesNotExist:
        logger.warning(f'Target user not found: {user_id}')
        messages.error(request, '用户不存在')
        return redirect('messaging:conversation_list')
    except IntegrityError as e:
        logger.error(f'Integrity error during conversation creation: {e}')
        messages.error(request, '创建对话失败，请稍后重试')
    except Exception as e:
        logger.error(f'Error during conversation creation: {e}', exc_info=True)
        messages.error(request, '创建对话失败，请稍后重试')
    
    return redirect('messaging:conversation_list')

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Max
from .models import Conversation, Message
from .forms import MessageForm
from users.models import User
from products.models import Product

@login_required
def conversation_list(request):
    conversations = Conversation.objects.filter(
        participants=request.user
    ).annotate(
        last_message_time=Max('messages__created_at')
    ).order_by('-last_message_time')
    
    conversations_with_info = []
    for conv in conversations:
        other_user = conv.participants.exclude(id=request.user.id).first()
        last_message = conv.messages.order_by('-created_at').first()
        unread_count = conv.messages.filter(is_read=False).exclude(sender=request.user).count()
        
        conversations_with_info.append({
            'conversation': conv,
            'other_user': other_user,
            'last_message': last_message,
            'unread_count': unread_count,
        })
    
    return render(request, 'messaging/list.html', {'conversations': conversations_with_info})

@login_required
def conversation_detail(request, pk):
    conversation = get_object_or_404(Conversation, pk=pk, participants=request.user)
    
    messages_list = Message.objects.filter(conversation=conversation).order_by('created_at')
    messages_list.filter(is_read=False).exclude(sender=request.user).update(is_read=True)
    
    other_user = conversation.participants.exclude(id=request.user.id).first()
    
    if request.method == 'POST':
        form = MessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.conversation = conversation
            message.sender = request.user
            message.save()
            return redirect('messaging:conversation_detail', pk=pk)
    else:
        form = MessageForm()
    
    context = {
        'conversation': conversation,
        'messages': messages_list,
        'other_user': other_user,
        'form': form,
    }
    return render(request, 'messaging/detail.html', context)

@login_required
def conversation_start(request, user_id, product_id=None):
    target_user = get_object_or_404(User, id=user_id)
    
    if target_user == request.user:
        messages.error(request, '不能给自己发消息')
        return redirect('messaging:conversation_list')
    
    product = None
    if product_id:
        product = get_object_or_404(Product, id=product_id)
    
    existing = Conversation.objects.filter(
        participants=request.user
    ).filter(
        participants=target_user
    ).filter(
        product=product if product else None
    ).first()
    
    if existing:
        return redirect('messaging:conversation_detail', pk=existing.pk)
    
    conversation = Conversation.objects.create(product=product)
    conversation.participants.add(request.user, target_user)
    
    messages.success(request, '对话已创建')
    return redirect('messaging:conversation_detail', pk=conversation.pk)

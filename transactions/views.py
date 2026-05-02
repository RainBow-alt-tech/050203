from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.db import IntegrityError
from django.db.transaction import atomic
from django.utils import timezone
from datetime import timedelta
import logging

from .models import Transaction, Review
from .forms import TransactionForm, ReviewForm
from products.models import Product
from campus_market.decorators import transaction_participant_required
from campus_market.utils import (
    validate_text_length, sanitize_text, get_safe_int, paginate_queryset
)

logger = logging.getLogger(__name__)

VALID_TRANSACTION_STATUSES = ['pending', 'confirmed', 'in_progress', 'completed', 'cancelled', 'disputed']
VALID_RATINGS = [1, 2, 3, 4, 5]

@login_required
def transaction_list(request):
    try:
        transactions_qs = Transaction.objects.filter(
            Q(buyer=request.user) | Q(seller=request.user)
        ).select_related(
            'product', 'buyer', 'seller', 'pickup_point'
        ).order_by('-created_at')
        
        status = request.GET.get('status', '').strip()
        if status and status in VALID_TRANSACTION_STATUSES:
            transactions_qs = transactions_qs.filter(status=status)
        
        transactions, paginator = paginate_queryset(request, transactions_qs, per_page=10)
        
        logger.info(f'User {request.user.username} viewed their transaction list')
        
        return render(request, 'transactions/list.html', {
            'transactions': transactions,
            'current_status': status,
            'paginator': paginator,
        })
        
    except Exception as e:
        logger.error(f'Error in transaction_list: {e}', exc_info=True)
        messages.error(request, '加载交易列表失败')
        return render(request, 'transactions/list.html', {
            'transactions': [],
            'current_status': '',
            'paginator': None,
        })

@login_required
@transaction_participant_required
def transaction_detail(request, pk):
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的交易ID')
        return redirect('transactions:transaction_list')
    
    try:
        transaction = Transaction.objects.select_related(
            'product', 'buyer', 'seller', 'pickup_point'
        ).get(pk=pk)
        
        if request.user not in [transaction.buyer, transaction.seller]:
            logger.warning(f'User {request.user.username} attempted to access transaction {pk} without permission')
            messages.error(request, '无权查看此交易')
            return redirect('transactions:transaction_list')
        
        reviews = Review.objects.filter(
            transaction=transaction
        ).select_related('reviewer', 'reviewee').order_by('-created_at')
        
        has_reviewed = reviews.filter(reviewer=request.user).exists()
        
        context = {
            'transaction': transaction,
            'reviews': reviews,
            'has_reviewed': has_reviewed,
        }
        
        return render(request, 'transactions/detail.html', context)
        
    except Transaction.DoesNotExist:
        logger.warning(f'Transaction not found: {pk}')
        messages.error(request, '交易不存在')
        return redirect('transactions:transaction_list')
    except Exception as e:
        logger.error(f'Error in transaction_detail: {e}', exc_info=True)
        messages.error(request, '加载交易详情失败')
        return redirect('transactions:transaction_list')

@login_required
def transaction_confirm(request, pk):
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的交易ID')
        return redirect('transactions:transaction_list')
    
    if request.method == 'GET':
        try:
            transaction = Transaction.objects.select_related(
                'product', 'buyer', 'seller', 'pickup_point'
            ).get(pk=pk, status='pending')
            
            if request.user != transaction.seller:
                logger.warning(f'User {request.user.username} attempted to confirm transaction {pk} as non-seller')
                messages.error(request, '只有卖家可以确认交易')
                return redirect('transactions:transaction_detail', pk=pk)
            
            form = TransactionForm(instance=transaction)
            return render(request, 'transactions/confirm.html', {
                'form': form, 
                'transaction': transaction
            })
            
        except Transaction.DoesNotExist:
            logger.warning(f'Transaction {pk} not found or not in pending status')
            messages.error(request, '交易不存在或状态不正确')
            return redirect('transactions:transaction_list')
    
    if request.method == 'POST':
        try:
            transaction = Transaction.objects.select_related(
                'product', 'buyer', 'seller'
            ).get(pk=pk, status='pending')
            
            if request.user != transaction.seller:
                logger.warning(f'User {request.user.username} attempted to confirm transaction {pk} as non-seller')
                messages.error(request, '只有卖家可以确认交易')
                return redirect('transactions:transaction_detail', pk=pk)
            
            notes = request.POST.get('notes', '').strip()
            notes = sanitize_text(notes)
            
            is_valid, error_msg = validate_text_length(notes, max_length=500, field_name='备注')
            if not is_valid:
                messages.error(request, error_msg)
                form = TransactionForm(request.POST, instance=transaction)
                return render(request, 'transactions/confirm.html', {
                    'form': form, 
                    'transaction': transaction
                })
            
            with atomic():
                transaction.status = 'confirmed'
                transaction.notes = notes
                transaction.save(update_fields=['status', 'notes', 'updated_at'])
                
                logger.info(f'User {request.user.username} confirmed transaction {pk}')
                messages.success(request, '交易已确认')
            
            return redirect('transactions:transaction_detail', pk=pk)
            
        except Transaction.DoesNotExist:
            logger.warning(f'Transaction {pk} not found or not in pending status')
            messages.error(request, '交易不存在或状态不正确')
            return redirect('transactions:transaction_list')
        except IntegrityError as e:
            logger.error(f'Integrity error during transaction confirmation: {e}')
            messages.error(request, '操作失败，请稍后重试')
        except Exception as e:
            logger.error(f'Error during transaction confirmation: {e}', exc_info=True)
            messages.error(request, '确认交易失败，请稍后重试')
        
        form = TransactionForm(request.POST, instance=transaction)
        return render(request, 'transactions/confirm.html', {
            'form': form, 
            'transaction': transaction
        })

@login_required
@transaction_participant_required
def transaction_complete(request, pk):
    if request.method != 'POST':
        messages.error(request, '无效的请求方法')
        return redirect('transactions:transaction_list')
    
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的交易ID')
        return redirect('transactions:transaction_list')
    
    try:
        transaction = Transaction.objects.select_related(
            'product', 'buyer', 'seller'
        ).get(pk=pk)
        
        if request.user not in [transaction.buyer, transaction.seller]:
            logger.warning(f'User {request.user.username} attempted to complete transaction {pk} without permission')
            messages.error(request, '无权操作此交易')
            return redirect('transactions:transaction_list')
        
        if transaction.status not in ['confirmed', 'in_progress']:
            logger.warning(f'User {request.user.username} attempted to complete transaction {pk} with invalid status: {transaction.status}')
            messages.error(request, '交易状态不正确，无法完成')
            return redirect('transactions:transaction_detail', pk=pk)
        
        with atomic():
            transaction.status = 'completed'
            transaction.completed_at = timezone.now()
            transaction.save(update_fields=['status', 'completed_at', 'updated_at'])
            
            product = transaction.product
            if product:
                product.status = 'sold'
                product.save(update_fields=['status', 'updated_at'])
            
            logger.info(f'User {request.user.username} completed transaction {pk}')
            messages.success(request, '交易已完成，请进行评价')
        
        return redirect('transactions:transaction_detail', pk=pk)
        
    except Transaction.DoesNotExist:
        logger.warning(f'Transaction not found: {pk}')
        messages.error(request, '交易不存在')
        return redirect('transactions:transaction_list')
    except IntegrityError as e:
        logger.error(f'Integrity error during transaction completion: {e}')
        messages.error(request, '操作失败，请稍后重试')
    except Exception as e:
        logger.error(f'Error during transaction completion: {e}', exc_info=True)
        messages.error(request, '完成交易失败，请稍后重试')
    
    return redirect('transactions:transaction_detail', pk=pk)

@login_required
@transaction_participant_required
def transaction_cancel(request, pk):
    if request.method != 'POST':
        messages.error(request, '无效的请求方法')
        return redirect('transactions:transaction_list')
    
    pk = get_safe_int(pk, default=0)
    if pk == 0:
        messages.error(request, '无效的交易ID')
        return redirect('transactions:transaction_list')
    
    try:
        transaction = Transaction.objects.select_related(
            'product', 'buyer', 'seller'
        ).get(pk=pk)
        
        if request.user not in [transaction.buyer, transaction.seller]:
            logger.warning(f'User {request.user.username} attempted to cancel transaction {pk} without permission')
            messages.error(request, '无权操作此交易')
            return redirect('transactions:transaction_list')
        
        if transaction.status not in ['pending', 'confirmed']:
            logger.warning(f'User {request.user.username} attempted to cancel transaction {pk} with invalid status: {transaction.status}')
            messages.error(request, '无法取消此交易')
            return redirect('transactions:transaction_detail', pk=pk)
        
        with atomic():
            transaction.status = 'cancelled'
            transaction.save(update_fields=['status', 'updated_at'])
            
            logger.info(f'User {request.user.username} cancelled transaction {pk}')
            messages.success(request, '交易已取消')
        
        return redirect('transactions:transaction_list')
        
    except Transaction.DoesNotExist:
        logger.warning(f'Transaction not found: {pk}')
        messages.error(request, '交易不存在')
        return redirect('transactions:transaction_list')
    except IntegrityError as e:
        logger.error(f'Integrity error during transaction cancellation: {e}')
        messages.error(request, '操作失败，请稍后重试')
    except Exception as e:
        logger.error(f'Error during transaction cancellation: {e}', exc_info=True)
        messages.error(request, '取消交易失败，请稍后重试')
    
    return redirect('transactions:transaction_detail', pk=pk)

@login_required
@transaction_participant_required
def review_create(request, transaction_pk):
    transaction_pk = get_safe_int(transaction_pk, default=0)
    if transaction_pk == 0:
        messages.error(request, '无效的交易ID')
        return redirect('transactions:transaction_list')
    
    try:
        transaction = Transaction.objects.select_related(
            'product', 'buyer', 'seller'
        ).get(pk=transaction_pk)
        
        if transaction.status != 'completed':
            logger.warning(f'User {request.user.username} attempted to review incomplete transaction {transaction_pk}')
            messages.error(request, '只能对已完成的交易进行评价')
            return redirect('transactions:transaction_detail', pk=transaction_pk)
        
        if request.user == transaction.buyer:
            reviewee = transaction.seller
            role = 'buyer'
        elif request.user == transaction.seller:
            reviewee = transaction.buyer
            role = 'seller'
        else:
            logger.warning(f'User {request.user.username} attempted to review transaction {transaction_pk} without being a participant')
            messages.error(request, '无权评价此交易')
            return redirect('transactions:transaction_list')
        
        existing_review = Review.objects.filter(
            transaction=transaction, 
            reviewer=request.user
        ).first()
        
        if existing_review:
            logger.warning(f'User {request.user.username} attempted to review transaction {transaction_pk} again')
            messages.error(request, '您已评价过此交易')
            return redirect('transactions:transaction_detail', pk=transaction_pk)
        
        if request.method == 'POST':
            rating = get_safe_int(request.POST.get('rating', '0'), default=0)
            content = request.POST.get('content', '').strip()
            
            content = sanitize_text(content)
            
            if rating not in VALID_RATINGS:
                messages.error(request, '请选择有效的评分')
                form = ReviewForm(request.POST)
                return render(request, 'transactions/review.html', {
                    'form': form, 
                    'transaction': transaction, 
                    'reviewee': reviewee
                })
            
            is_valid, error_msg = validate_text_length(content, min_length=5, max_length=500, field_name='评价内容')
            if not is_valid:
                messages.error(request, error_msg)
                form = ReviewForm(request.POST)
                return render(request, 'transactions/review.html', {
                    'form': form, 
                    'transaction': transaction, 
                    'reviewee': reviewee
                })
            
            is_anonymous = request.POST.get('is_anonymous') == 'on'
            
            with atomic():
                review = Review.objects.create(
                    transaction=transaction,
                    reviewer=request.user,
                    reviewee=reviewee,
                    role=role,
                    rating=rating,
                    content=content,
                    is_anonymous=is_anonymous,
                )
                
                logger.info(f'User {request.user.username} created review for transaction {transaction_pk}')
                messages.success(request, '评价成功！')
            
            return redirect('transactions:transaction_detail', pk=transaction_pk)
        
        else:
            form = ReviewForm()
        
        return render(request, 'transactions/review.html', {
            'form': form, 
            'transaction': transaction, 
            'reviewee': reviewee
        })
        
    except Transaction.DoesNotExist:
        logger.warning(f'Transaction not found: {transaction_pk}')
        messages.error(request, '交易不存在')
        return redirect('transactions:transaction_list')
    except IntegrityError as e:
        logger.error(f'Integrity error during review creation: {e}')
        messages.error(request, '提交评价失败，请稍后重试')
    except Exception as e:
        logger.error(f'Error during review creation: {e}', exc_info=True)
        messages.error(request, '提交评价失败，请稍后重试')
    
    return redirect('transactions:transaction_detail', pk=transaction_pk)

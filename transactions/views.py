from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from .models import Transaction, Review
from .forms import TransactionForm, ReviewForm
from products.models import Product

@login_required
def transaction_list(request):
    transactions = Transaction.objects.filter(
        Q(buyer=request.user) | Q(seller=request.user)
    ).select_related('product', 'buyer', 'seller')
    
    status = request.GET.get('status')
    if status:
        transactions = transactions.filter(status=status)
    
    return render(request, 'transactions/list.html', {'transactions': transactions, 'current_status': status})

@login_required
def transaction_detail(request, pk):
    transaction = get_object_or_404(Transaction, pk=pk)
    
    if request.user not in [transaction.buyer, transaction.seller]:
        messages.error(request, '无权查看此交易')
        return redirect('transactions:transaction_list')
    
    reviews = Review.objects.filter(transaction=transaction)
    has_reviewed = reviews.filter(reviewer=request.user).exists()
    
    context = {
        'transaction': transaction,
        'reviews': reviews,
        'has_reviewed': has_reviewed,
    }
    return render(request, 'transactions/detail.html', context)

@login_required
def transaction_confirm(request, pk):
    transaction = get_object_or_404(Transaction, pk=pk, status='pending')
    
    if request.user != transaction.seller:
        messages.error(request, '只有卖家可以确认交易')
        return redirect('transactions:transaction_detail', pk=pk)
    
    if request.method == 'POST':
        form = TransactionForm(request.POST, instance=transaction)
        if form.is_valid():
            transaction = form.save(commit=False)
            transaction.status = 'confirmed'
            transaction.save()
            messages.success(request, '交易已确认')
            return redirect('transactions:transaction_detail', pk=pk)
    else:
        form = TransactionForm(instance=transaction)
    
    return render(request, 'transactions/confirm.html', {'form': form, 'transaction': transaction})

@login_required
def transaction_complete(request, pk):
    transaction = get_object_or_404(Transaction, pk=pk)
    
    if request.user not in [transaction.buyer, transaction.seller]:
        messages.error(request, '无权操作此交易')
        return redirect('transactions:transaction_list')
    
    if transaction.status not in ['confirmed', 'in_progress']:
        messages.error(request, '交易状态不正确')
        return redirect('transactions:transaction_detail', pk=pk)
    
    transaction.status = 'completed'
    transaction.save()
    
    product = transaction.product
    product.status = 'sold'
    product.save()
    
    messages.success(request, '交易已完成，请进行评价')
    return redirect('transactions:transaction_detail', pk=pk)

@login_required
def transaction_cancel(request, pk):
    transaction = get_object_or_404(Transaction, pk=pk)
    
    if request.user not in [transaction.buyer, transaction.seller]:
        messages.error(request, '无权操作此交易')
        return redirect('transactions:transaction_list')
    
    if transaction.status not in ['pending', 'confirmed']:
        messages.error(request, '无法取消此交易')
        return redirect('transactions:transaction_detail', pk=pk)
    
    transaction.status = 'cancelled'
    transaction.save()
    messages.success(request, '交易已取消')
    return redirect('transactions:transaction_list')

@login_required
def review_create(request, transaction_pk):
    transaction = get_object_or_404(Transaction, pk=transaction_pk)
    
    if transaction.status != 'completed':
        messages.error(request, '只能对已完成的交易进行评价')
        return redirect('transactions:transaction_detail', pk=transaction_pk)
    
    if request.user == transaction.buyer:
        reviewee = transaction.seller
        role = 'buyer'
    elif request.user == transaction.seller:
        reviewee = transaction.buyer
        role = 'seller'
    else:
        messages.error(request, '无权评价此交易')
        return redirect('transactions:transaction_list')
    
    if Review.objects.filter(transaction=transaction, reviewer=request.user).exists():
        messages.error(request, '您已评价过此交易')
        return redirect('transactions:transaction_detail', pk=transaction_pk)
    
    if request.method == 'POST':
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.transaction = transaction
            review.reviewer = request.user
            review.reviewee = reviewee
            review.role = role
            review.save()
            messages.success(request, '评价成功！')
            return redirect('transactions:transaction_detail', pk=transaction_pk)
    else:
        form = ReviewForm()
    
    return render(request, 'transactions/review.html', {'form': form, 'transaction': transaction, 'reviewee': reviewee})

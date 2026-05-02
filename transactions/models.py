from django.db import models
from django.utils import timezone

class Transaction(models.Model):
    STATUS_CHOICES = (
        ('pending', '待确认'),
        ('confirmed', '已确认'),
        ('in_progress', '交易中'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
        ('disputed', '有纠纷'),
    )

    product = models.ForeignKey('products.Product', on_delete=models.CASCADE, related_name='transactions', verbose_name='商品')
    buyer = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='buy_transactions', verbose_name='买家')
    seller = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='sell_transactions', verbose_name='卖家')
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='交易价格')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name='交易状态')
    pickup_point = models.ForeignKey('campus.PickupPoint', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='自提点')
    meet_time = models.DateTimeField(null=True, blank=True, verbose_name='约定见面时间')
    notes = models.TextField(blank=True, verbose_name='备注')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name='完成时间')

    class Meta:
        db_table = 'transactions'
        verbose_name = '交易'
        verbose_name_plural = '交易'
        ordering = ['-created_at']

    def __str__(self):
        return f"交易 #{self.id} - {self.product.title}"

class Review(models.Model):
    RATING_CHOICES = (
        (1, '1星'),
        (2, '2星'),
        (3, '3星'),
        (4, '4星'),
        (5, '5星'),
    )
    ROLE_CHOICES = (
        ('buyer', '买家评价'),
        ('seller', '卖家评价'),
    )

    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='reviews', verbose_name='交易')
    reviewer = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='given_reviews', verbose_name='评价者')
    reviewee = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='received_reviews', verbose_name='被评价者')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, verbose_name='角色')
    rating = models.IntegerField(choices=RATING_CHOICES, verbose_name='评分')
    content = models.TextField(verbose_name='评价内容')
    is_anonymous = models.BooleanField(default=False, verbose_name='是否匿名')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='评价时间')

    class Meta:
        db_table = 'reviews'
        verbose_name = '信用评价'
        verbose_name_plural = '信用评价'
        unique_together = ['transaction', 'reviewer']
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.reviewer.username} 评价 {self.reviewee.username}"

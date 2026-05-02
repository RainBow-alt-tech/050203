from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone

class User(AbstractUser):
    phone = models.CharField(max_length=20, blank=True, verbose_name='手机号')
    student_id = models.CharField(max_length=20, blank=True, verbose_name='学号')
    campus = models.ForeignKey('campus.Campus', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='所属校区')
    avatar = models.ImageField(upload_to='avatars/', default='avatars/default.png', verbose_name='头像')
    credit_score = models.IntegerField(default=100, verbose_name='信用分')
    is_verified = models.BooleanField(default=False, verbose_name='是否实名认证')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='注册时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'users'
        verbose_name = '用户'
        verbose_name_plural = '用户'

    def __str__(self):
        return self.username

class CreditRecord(models.Model):
    CREDIT_TYPE_CHOICES = (
        ('positive', '加分'),
        ('negative', '扣分'),
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='credit_records', verbose_name='用户')
    type = models.CharField(max_length=10, choices=CREDIT_TYPE_CHOICES, verbose_name='类型')
    score = models.IntegerField(verbose_name='分数')
    reason = models.TextField(verbose_name='原因')
    related_transaction = models.ForeignKey('transactions.Transaction', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='相关交易')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='记录时间')

    class Meta:
        db_table = 'credit_records'
        verbose_name = '信用记录'
        verbose_name_plural = '信用记录'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.reason}"

class Favorite(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favorites', verbose_name='用户')
    product = models.ForeignKey('products.Product', on_delete=models.CASCADE, related_name='favorited_by', verbose_name='商品')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='收藏时间')

    class Meta:
        db_table = 'favorites'
        verbose_name = '收藏'
        verbose_name_plural = '收藏'
        unique_together = ['user', 'product']

    def __str__(self):
        return f"{self.user.username} 收藏了 {self.product.title}"

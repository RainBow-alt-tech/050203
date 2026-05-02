from django.db import models
from django.utils import timezone

class AuditLog(models.Model):
    ACTION_CHOICES = (
        ('approve', '审核通过'),
        ('reject', '审核不通过'),
        ('suspend', '暂停'),
        ('activate', '启用'),
        ('delete', '删除'),
        ('edit', '编辑'),
    )

    admin = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='audit_logs', verbose_name='管理员')
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, verbose_name='操作类型')
    target_type = models.CharField(max_length=50, verbose_name='目标类型')
    target_id = models.IntegerField(verbose_name='目标ID')
    target_name = models.CharField(max_length=200, blank=True, verbose_name='目标名称')
    reason = models.TextField(blank=True, verbose_name='原因')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='操作时间')

    class Meta:
        db_table = 'audit_logs'
        verbose_name = '审核日志'
        verbose_name_plural = '审核日志'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.admin.username} - {self.get_action_display()}"

class UserSuspension(models.Model):
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='suspensions', verbose_name='用户')
    admin = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, related_name='handled_suspensions', verbose_name='处理管理员')
    reason = models.TextField(verbose_name='封禁原因')
    start_date = models.DateTimeField(verbose_name='开始时间')
    end_date = models.DateTimeField(null=True, blank=True, verbose_name='结束时间（空表示永久）')
    is_active = models.BooleanField(default=True, verbose_name='是否生效')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        db_table = 'user_suspensions'
        verbose_name = '用户封禁记录'
        verbose_name_plural = '用户封禁记录'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - 封禁记录"

class DailyStats(models.Model):
    date = models.DateField(unique=True, verbose_name='日期')
    total_users = models.IntegerField(default=0, verbose_name='总用户数')
    new_users = models.IntegerField(default=0, verbose_name='新增用户')
    total_products = models.IntegerField(default=0, verbose_name='总商品数')
    new_products = models.IntegerField(default=0, verbose_name='新增商品')
    total_transactions = models.IntegerField(default=0, verbose_name='总交易数')
    completed_transactions = models.IntegerField(default=0, verbose_name='完成交易数')
    transaction_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name='交易金额')
    new_reports = models.IntegerField(default=0, verbose_name='新增举报')
    total_views = models.IntegerField(default=0, verbose_name='总浏览量')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        db_table = 'daily_stats'
        verbose_name = '每日统计'
        verbose_name_plural = '每日统计'
        ordering = ['-date']

    def __str__(self):
        return f"统计 - {self.date}"

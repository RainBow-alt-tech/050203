from django.db import models
from django.utils import timezone

class Campus(models.Model):
    name = models.CharField(max_length=100, verbose_name='校区名称')
    address = models.CharField(max_length=200, verbose_name='校区地址')
    city = models.CharField(max_length=50, verbose_name='城市')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')
    sort_order = models.IntegerField(default=0, verbose_name='排序')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        db_table = 'campuses'
        verbose_name = '校区'
        verbose_name_plural = '校区'
        ordering = ['sort_order']

    def __str__(self):
        return self.name

class PickupPoint(models.Model):
    campus = models.ForeignKey(Campus, on_delete=models.CASCADE, related_name='pickup_points', verbose_name='所属校区')
    name = models.CharField(max_length=100, verbose_name='自提点名称')
    location = models.CharField(max_length=200, verbose_name='具体位置')
    description = models.TextField(blank=True, verbose_name='描述')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')
    sort_order = models.IntegerField(default=0, verbose_name='排序')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        db_table = 'pickup_points'
        verbose_name = '自提点'
        verbose_name_plural = '自提点'
        ordering = ['sort_order']

    def __str__(self):
        return f"{self.campus.name} - {self.name}"

class Report(models.Model):
    TYPE_CHOICES = (
        ('product', '商品违规'),
        ('user', '用户违规'),
        ('comment', '评论违规'),
        ('message', '消息违规'),
    )
    STATUS_CHOICES = (
        ('pending', '待处理'),
        ('processing', '处理中'),
        ('resolved', '已处理'),
        ('rejected', '驳回'),
    )

    type = models.CharField(max_length=20, choices=TYPE_CHOICES, verbose_name='举报类型')
    reporter = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='reports', verbose_name='举报人')
    reported_user = models.ForeignKey('users.User', on_delete=models.CASCADE, null=True, blank=True, related_name='reported_by', verbose_name='被举报用户')
    product = models.ForeignKey('products.Product', on_delete=models.CASCADE, null=True, blank=True, related_name='reports', verbose_name='被举报商品')
    comment = models.ForeignKey('products.ProductComment', on_delete=models.CASCADE, null=True, blank=True, verbose_name='被举报评论')
    reason = models.CharField(max_length=100, verbose_name='举报原因')
    description = models.TextField(verbose_name='详细描述')
    evidence = models.ImageField(upload_to='reports/', blank=True, verbose_name='证据图片')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name='处理状态')
    handler = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='handled_reports', verbose_name='处理人')
    handle_result = models.TextField(blank=True, verbose_name='处理结果')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='举报时间')
    handled_at = models.DateTimeField(null=True, blank=True, verbose_name='处理时间')

    class Meta:
        db_table = 'reports'
        verbose_name = '违规举报'
        verbose_name_plural = '违规举报'
        ordering = ['-created_at']

    def __str__(self):
        return f"举报 #{self.id} - {self.get_type_display()}"

class AccessLog(models.Model):
    user = models.ForeignKey('users.User', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='用户')
    ip_address = models.GenericIPAddressField(verbose_name='IP地址')
    user_agent = models.TextField(blank=True, verbose_name='用户代理')
    is_on_campus = models.BooleanField(default=False, verbose_name='是否校内访问')
    campus = models.ForeignKey(Campus, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='检测到的校区')
    action = models.CharField(max_length=100, verbose_name='操作')
    target = models.CharField(max_length=200, blank=True, verbose_name='目标')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='访问时间')

    class Meta:
        db_table = 'access_logs'
        verbose_name = '访问日志'
        verbose_name_plural = '访问日志'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.ip_address} - {self.action} - {self.created_at}"

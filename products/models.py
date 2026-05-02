from django.db import models
from django.utils import timezone

class Category(models.Model):
    name = models.CharField(max_length=50, verbose_name='分类名称')
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='children', verbose_name='父分类')
    icon = models.ImageField(upload_to='category_icons/', blank=True, verbose_name='分类图标')
    sort_order = models.IntegerField(default=0, verbose_name='排序')
    is_active = models.BooleanField(default=True, verbose_name='是否启用')

    class Meta:
        db_table = 'categories'
        verbose_name = '商品分类'
        verbose_name_plural = '商品分类'
        ordering = ['sort_order']

    def __str__(self):
        return self.name

class Product(models.Model):
    STATUS_CHOICES = (
        ('draft', '草稿'),
        ('pending', '待审核'),
        ('active', '上架'),
        ('sold', '已售出'),
        ('offline', '下架'),
        ('rejected', '审核不通过'),
    )
    TYPE_CHOICES = (
        ('sell', '出售'),
        ('buy', '求购'),
        ('free', '免费赠送'),
    )

    title = models.CharField(max_length=100, verbose_name='商品标题')
    description = models.TextField(verbose_name='商品描述')
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='价格')
    original_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name='原价')
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='products', verbose_name='分类')
    seller = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='products', verbose_name='卖家')
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, default='sell', verbose_name='商品类型')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', verbose_name='状态')
    views = models.IntegerField(default=0, verbose_name='浏览量')
    likes = models.IntegerField(default=0, verbose_name='点赞数')
    is_negotiable = models.BooleanField(default=False, verbose_name='是否可议价')
    is_new = models.BooleanField(default=False, verbose_name='是否全新')
    location = models.ForeignKey('campus.PickupPoint', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='自提点')
    campus = models.ForeignKey('campus.Campus', on_delete=models.SET_NULL, null=True, blank=True, verbose_name='所属校区')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')
    publish_at = models.DateTimeField(null=True, blank=True, verbose_name='发布时间')

    class Meta:
        db_table = 'products'
        verbose_name = '商品'
        verbose_name_plural = '商品'
        ordering = ['-created_at']

    def __str__(self):
        return self.title

class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images', verbose_name='商品')
    image = models.ImageField(upload_to='products/', verbose_name='图片')
    sort_order = models.IntegerField(default=0, verbose_name='排序')
    is_cover = models.BooleanField(default=False, verbose_name='是否封面')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')

    class Meta:
        db_table = 'product_images'
        verbose_name = '商品图片'
        verbose_name_plural = '商品图片'
        ordering = ['sort_order']

    def __str__(self):
        return f"{self.product.title} - 图片"

class ProductComment(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='comments', verbose_name='商品')
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='product_comments', verbose_name='评论者')
    content = models.TextField(verbose_name='评论内容')
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='replies', verbose_name='父评论')
    is_anonymous = models.BooleanField(default=False, verbose_name='是否匿名')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='评论时间')

    class Meta:
        db_table = 'product_comments'
        verbose_name = '商品评论'
        verbose_name_plural = '商品评论'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} 评论了 {self.product.title}"

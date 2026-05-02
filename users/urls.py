from django.urls import path
from . import views

app_name = 'users'

urlpatterns = [
    path('register/', views.register, name='register'),
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('profile/', views.profile, name='profile'),
    path('favorites/', views.favorite_list, name='favorite_list'),
    path('favorites/add/<int:product_id>/', views.favorite_add, name='favorite_add'),
    path('favorites/remove/<int:product_id>/', views.favorite_remove, name='favorite_remove'),
    path('credit/', views.credit_records, name='credit_records'),
    path('my-products/', views.my_products, name='my_products'),
]

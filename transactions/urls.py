from django.urls import path
from . import views

app_name = 'transactions'

urlpatterns = [
    path('', views.transaction_list, name='transaction_list'),
    path('<int:pk>/', views.transaction_detail, name='transaction_detail'),
    path('<int:pk>/confirm/', views.transaction_confirm, name='transaction_confirm'),
    path('<int:pk>/complete/', views.transaction_complete, name='transaction_complete'),
    path('<int:pk>/cancel/', views.transaction_cancel, name='transaction_cancel'),
    path('<int:transaction_pk>/review/', views.review_create, name='review_create'),
]

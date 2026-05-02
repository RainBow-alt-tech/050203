from django.urls import path
from . import views

app_name = 'management'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('products/audit/', views.product_audit_list, name='product_audit_list'),
    path('products/audit/<int:pk>/', views.product_audit_action, name='product_audit_action'),
    path('users/', views.user_list, name='user_list'),
    path('users/<int:user_id>/suspend/', views.user_suspend, name='user_suspend'),
    path('reports/', views.report_list, name='report_list'),
    path('reports/<int:pk>/handle/', views.report_handle, name='report_handle'),
]

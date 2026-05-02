from django.urls import path
from . import views

app_name = 'messaging'

urlpatterns = [
    path('', views.conversation_list, name='conversation_list'),
    path('<int:pk>/', views.conversation_detail, name='conversation_detail'),
    path('start/<int:user_id>/', views.conversation_start, name='conversation_start'),
    path('start/<int:user_id>/product/<int:product_id>/', views.conversation_start, name='conversation_start_product'),
]

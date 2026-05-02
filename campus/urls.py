from django.urls import path
from . import views

app_name = 'campus'

urlpatterns = [
    path('', views.campus_list, name='campus_list'),
    path('<int:campus_id>/pickup-points/', views.pickup_points, name='pickup_points'),
    path('report/', views.report_create, name='report_create'),
    path('my-reports/', views.my_reports, name='my_reports'),
]

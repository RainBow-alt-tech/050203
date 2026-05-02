from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', RedirectView.as_view(url='/products/', permanent=False)),
    path('users/', include('users.urls')),
    path('products/', include('products.urls')),
    path('transactions/', include('transactions.urls')),
    path('messaging/', include('messaging.urls')),
    path('campus/', include('campus.urls')),
    path('management/', include('management.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

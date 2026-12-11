from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('users.urls')),
    path('api/', include('listings.urls')),
    path('api/', include('cart.urls')),
    path('api/', include('orders.urls')),
    path('api/', include('notifications.urls')),
    path('api/', include('chat.urls')),
    path('api/', include('reviews.urls')),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path(
        'api/docs/',
        SpectacularSwaggerView.as_view(url_name='schema'),
        name='swagger_ui',
    ),
]

if settings.DEV_TOOLS_ENABLED:
    from debug_toolbar.toolbar import debug_toolbar_urls

    urlpatterns += [
        path('silk/', include('silk.urls', namespace='silk')),
        *debug_toolbar_urls(),
    ]

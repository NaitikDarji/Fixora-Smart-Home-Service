"""
URL configuration for Fixora project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.urls import include, path

from booking.admin import fixora_admin_site
from booking import views

urlpatterns = [
    path('admin/', fixora_admin_site.urls),
    path('', views.home_page, name='home'),
    path('customer/home/', views.customer_home_page, name='customer-home'),
    path('customer/services/', views.customer_services_page, name='customer-services'),
    path('services/', views.services_page, name='services'),
    path('bookings/', views.bookings_page, name='bookings'),
    path('login/', views.login_page, name='login'),
    path(
        'password-reset/',
        views.password_reset_page,
        name='password_reset',
    ),
    path(
        'password-reset/<str:uidb64>/<str:token>/',
        views.password_reset_confirm_page,
        name='password_reset_confirm',
    ),
    path('register/', views.register_page, name='register'),
    path('provider-login/', views.provider_login_page, name='provider-login'),
    path('provider-register/', views.provider_register_page, name='provider-register'),
    path('become-provider/', views.provider_application_page, name='provider-application'),
    path('about-us/', views.about_page, name='about'),
    path('contact-us/', views.contact_page, name='contact'),
    path('customer/<str:page>/', views.customer_portal_page, name='customer-portal'),
    path('provider/<str:page>/', views.provider_portal_page, name='provider-portal'),
    path('api/', include('booking.urls')),
]

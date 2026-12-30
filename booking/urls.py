from django.urls import path

from . import views

urlpatterns = [
    path('services/', views.service_catalog, name='api-services'),
    path('providers/', views.provider_directory, name='api-provider-directory'),
    path('auth/register/', views.register_customer, name='api-register'),
    path('auth/login/', views.login_customer, name='api-login'),
    path('auth/logout/', views.logout_customer, name='api-logout'),
    path('auth/me/', views.current_customer, name='api-current-customer'),
    path(
        'auth/password-reset/request/',
        views.request_password_reset_email,
        name='api-password-reset-request',
    ),
    path(
        'auth/password-reset/confirm/',
        views.confirm_password_reset_email,
        name='api-password-reset-confirm',
    ),
    path('customer/profile/', views.customer_profile, name='api-customer-profile'),
    path(
        'customer/change-password/',
        views.customer_change_password,
        name='api-customer-change-password',
    ),
    path('customer/payments/', views.customer_payments, name='api-customer-payments'),
    path('customer/reviews/', views.customer_reviews, name='api-customer-reviews'),
    path('bookings/', views.booking_collection, name='api-bookings'),
    path(
        'bookings/<int:booking_id>/',
        views.booking_detail,
        name='api-booking-detail',
    ),
    path(
        'bookings/<int:booking_id>/cancel/',
        views.cancel_booking,
        name='api-cancel-booking',
    ),
    path('provider/', views.provider_portal_api, name='api-provider-portal'),
    path('provider/profile/', views.provider_profile, name='api-provider-profile'),
    path('provider/apply/', views.apply_as_provider, name='api-provider-apply'),
    path(
        'provider/bookings/<int:booking_id>/',
        views.provider_booking_action,
        name='api-provider-booking-action',
    ),
]

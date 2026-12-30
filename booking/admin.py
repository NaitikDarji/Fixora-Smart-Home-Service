from django.contrib import admin
from django.db.models import Count, Q

from .models import (
    Booking,
    CustomerActivity,
    CustomerProfile,
    Payment,
    ProviderProfile,
    Review,
)


class FixoraAdminSite(admin.AdminSite):
    site_header = 'Fixora'
    site_title = 'Fixora Admin'
    index_title = 'Operations desk'
    index_template = 'admin/index.html'

    def index(self, request, extra_context=None):
        context = {}
        if request.user.has_perm('booking.view_booking'):
            context['booking_dashboard_stats'] = Booking.objects.aggregate(
                total=Count('pk'),
                pending=Count('pk', filter=Q(booking_status='Pending')),
                completed=Count('pk', filter=Q(booking_status='Completed')),
            )
            context['recent_bookings'] = (
                Booking.objects.select_related('customer')
                .order_by('-created_at', '-pk')[:5]
            )
        if request.user.has_perm('booking.view_providerprofile'):
            context['pending_providers'] = (
                ProviderProfile.objects.filter(status='Pending review')
                .select_related('user')
                .order_by('-created_at', '-pk')[:5]
            )
            context['pending_provider_count'] = ProviderProfile.objects.filter(
                status='Pending review',
            ).count()
        if request.user.has_perm('booking.view_customerprofile'):
            context['customer_profile_count'] = CustomerProfile.objects.count()

        context.update(extra_context or {})
        return super().index(request, extra_context=context)


fixora_admin_site = FixoraAdminSite(name='admin')


@admin.register(Booking, site=fixora_admin_site)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'customer',
        'provider',
        'service_name',
        'date',
        'booking_status',
        'payment_method',
    )
    list_filter = ('booking_status', 'payment_method', 'date')
    search_fields = ('customer__email', 'service_name', 'address')
    readonly_fields = ('created_at',)
    list_select_related = ('customer', 'provider')
    date_hierarchy = 'date'
    list_per_page = 25


@admin.register(Payment, site=fixora_admin_site)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('booking', 'amount', 'payment_method', 'status', 'created_at')
    list_filter = ('payment_method', 'status', 'created_at')
    search_fields = ('booking__customer__email', 'booking__service_name')
    readonly_fields = ('created_at', 'updated_at')
    list_select_related = ('booking', 'booking__customer')
    date_hierarchy = 'created_at'
    list_per_page = 25


@admin.register(CustomerProfile, site=fixora_admin_site)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'alternate_phone')
    search_fields = ('user__email', 'phone')
    list_select_related = ('user',)


@admin.register(CustomerActivity, site=fixora_admin_site)
class CustomerActivityAdmin(admin.ModelAdmin):
    list_display = ('customer', 'event_type', 'occurred_at')
    list_filter = ('event_type', 'occurred_at')
    search_fields = ('customer__user__email',)
    readonly_fields = ('customer', 'event_type', 'occurred_at')
    list_select_related = ('customer', 'customer__user')
    list_per_page = 25


@admin.register(ProviderProfile, site=fixora_admin_site)
class ProviderProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'service', 'city', 'status', 'created_at')
    list_filter = ('status', 'service', 'city')
    search_fields = ('user__email', 'user__first_name', 'phone')
    actions = ('approve_applications', 'reject_applications')
    list_select_related = ('user',)
    list_per_page = 25

    @admin.action(description='Approve selected provider applications')
    def approve_applications(self, request, queryset):
        queryset.update(status='Approved')

    @admin.action(description='Reject selected provider applications')
    def reject_applications(self, request, queryset):
        queryset.update(status='Rejected')


@admin.register(Review, site=fixora_admin_site)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('booking', 'customer', 'provider', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')
    search_fields = ('customer__email', 'provider__user__email', 'text')
    list_select_related = ('booking', 'customer', 'provider')

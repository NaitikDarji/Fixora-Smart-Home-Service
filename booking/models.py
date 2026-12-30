from django.conf import settings
from django.db import models


class CustomerProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='customer_profile',
    )
    phone = models.CharField(max_length=10)
    alternate_phone = models.CharField(max_length=10, blank=True)
    default_address = models.CharField(max_length=255, blank=True)
    saved_addresses = models.JSONField(default=list, blank=True)
    service_preferences = models.JSONField(default=list, blank=True)
    notification_preferences = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.user.email


class CustomerActivity(models.Model):
    EVENT_TYPES = [
        ('login', 'Login'),
        ('logout', 'Logout'),
    ]

    customer = models.ForeignKey(
        CustomerProfile,
        on_delete=models.CASCADE,
        related_name='activity_events',
    )
    event_type = models.CharField(max_length=10, choices=EVENT_TYPES)
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-occurred_at', '-pk']

    def __str__(self):
        return f'{self.customer.user.email} {self.event_type} at {self.occurred_at}'


class Booking(models.Model):
    PAYMENT_METHODS = [
        ('UPI', 'UPI'),
        ('Debit Card', 'Debit Card'),
        ('Credit Card', 'Credit Card'),
        ('Net Banking', 'Net Banking'),
        ('Mobile Wallet', 'Mobile Wallet'),
        ('Cash Payment', 'Cash Payment'),
    ]
    STATUSES = [
        ('Pending', 'Pending'),
        ('Accepted', 'Accepted'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
        ('Rejected', 'Rejected'),
    ]

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='service_bookings',
    )
    provider = models.ForeignKey(
        'ProviderProfile',
        on_delete=models.SET_NULL,
        related_name='bookings',
        blank=True,
        null=True,
    )
    service_id = models.PositiveSmallIntegerField()
    service_name = models.CharField(max_length=100)
    category = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    date = models.DateField()
    time = models.TimeField()
    contact_number = models.CharField(max_length=10)
    address = models.CharField(max_length=255)
    description = models.TextField(max_length=2000)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS)
    booking_status = models.CharField(
        max_length=20,
        choices=STATUSES,
        default='Pending',
    )
    verification_otp = models.CharField(max_length=6, blank=True)
    verified_otp_hash = models.CharField(max_length=128, blank=True)
    otp_verified = models.BooleanField(default=False)
    otp_verified_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f'{self.service_name} booking #{self.pk}'


class Payment(models.Model):
    METHODS = Booking.PAYMENT_METHODS
    STATUSES = [
        ('Pending Online Payment', 'Pending Online Payment'),
        ('Pay on Service', 'Pay on Service'),
        ('Paid', 'Paid'),
        ('Failed', 'Failed'),
    ]

    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name='payment',
    )
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=METHODS)
    status = models.CharField(
        max_length=30,
        choices=STATUSES,
        default='Pending Online Payment',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f'Payment for booking #{self.booking_id}'


class ProviderProfile(models.Model):
    STATUS_CHOICES = [
        ('Pending review', 'Pending review'),
        ('Approved', 'Approved'),
        ('Rejected', 'Rejected'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='provider_profile',
    )
    phone = models.CharField(max_length=10)
    service = models.CharField(max_length=100, blank=True)
    experience = models.CharField(max_length=50, blank=True)
    city = models.CharField(max_length=100, blank=True)
    about = models.TextField(max_length=2000, blank=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='Pending review',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.user.email


class Review(models.Model):
    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name='review',
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='service_reviews',
    )
    provider = models.ForeignKey(
        ProviderProfile,
        on_delete=models.CASCADE,
        related_name='reviews',
        blank=True,
        null=True,
    )
    rating = models.PositiveSmallIntegerField()
    text = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f'{self.rating}-star review for booking #{self.booking_id}'

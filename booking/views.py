import json
import logging
import secrets
import smtplib
from datetime import date, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, models, transaction
from django.db.models import Avg
from django.http import HttpResponseNotFound, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .catalog import SERVICES, SERVICES_BY_ID
from .forms import ContactForm
from .models import (
    Booking,
    CustomerActivity,
    CustomerProfile,
    Payment,
    ProviderProfile,
    Review,
)

User = get_user_model()
logger = logging.getLogger(__name__)
CUSTOMER_PAGES = {
    'dashboard',
    'my-bookings',
    'payments-wallet',
    'track-service',
    'reviews-ratings',
    'profile',
}
PROVIDER_PAGES = {
    'dashboard',
    'service-requests',
    'schedule',
    'earnings-payouts',
    'reviews-ratings',
    'profile',
    'verification',
}


@ensure_csrf_cookie
def home_page(request):
    return render(request, 'index.html')


@ensure_csrf_cookie
def services_page(request):
    return render(request, 'services.html')


@ensure_csrf_cookie
def customer_home_page(request):
    if not _authenticated_customer(request):
        if request.user.is_authenticated and request.session.get('fixora_account_type') == 'provider':
            return redirect('/provider/dashboard/')
        return redirect('/login/?next=/customer/home/')
    return render(
        request,
        'customer/customerhome.html',
        {'customer_mode': True, 'active_page': 'home'},
    )


@ensure_csrf_cookie
def customer_services_page(request):
    if not _authenticated_customer(request):
        if request.user.is_authenticated and request.session.get('fixora_account_type') == 'provider':
            return redirect('/provider/dashboard/')
        return redirect('/login/?next=/customer/services/')
    return render(
        request,
        'services.html',
        {'customer_mode': True, 'active_page': 'services'},
    )


@ensure_csrf_cookie
def bookings_page(request):
    return render(request, 'bookings.html')


@ensure_csrf_cookie
def login_page(request):
    return render(request, 'login.html')


@ensure_csrf_cookie
def password_reset_page(request):
    return render(request, 'registration/password_reset_form.html')


@ensure_csrf_cookie
def password_reset_confirm_page(request, uidb64, token):
    user = _password_reset_user(uidb64, token)
    return render(
        request,
        'registration/password_reset_form.html',
        {
            'reset_mode': 'confirm',
            'uidb64': uidb64,
            'token': token,
            'valid_reset_link': user is not None,
        },
    )


@ensure_csrf_cookie
def register_page(request):
    return render(request, 'register.html')


@ensure_csrf_cookie
def provider_login_page(request):
    return render(request, 'provider-login.html')


@ensure_csrf_cookie
def provider_register_page(request):
    return render(request, 'provider-register.html')


@ensure_csrf_cookie
def provider_application_page(request):
    return render(request, 'become-provider.html')


def about_page(request):
    return render(request, 'about.html')


@ensure_csrf_cookie
def contact_page(request):
    form = ContactForm(request.POST or None)
    sent = False
    if request.method == 'POST' and form.is_valid():
        try:
            EmailMessage(
                subject=f"Fixora contact: {form.cleaned_data['subject']}",
                body=(
                    f"From: {form.cleaned_data['name']} "
                    f"<{form.cleaned_data['email']}>\n\n"
                    f"{form.cleaned_data['message']}"
                ),
                from_email=None,
                to=['support@fixora.com'],
                reply_to=[form.cleaned_data['email']],
            ).send(fail_silently=False)
        except (OSError, smtplib.SMTPException):
            form.add_error(
                None,
                'We could not send your message right now. Please try again later '
                'or email support@fixora.com.',
            )
        else:
            sent = True
            form = ContactForm()
    return render(request, 'contact.html', {'form': form, 'sent': sent})


@ensure_csrf_cookie
def customer_portal_page(request, page):
    if page not in CUSTOMER_PAGES:
        return HttpResponseNotFound('Customer page not found.')
    if not _authenticated_customer(request):
        if request.user.is_authenticated and request.session.get('fixora_account_type') == 'provider':
            return redirect('/provider/dashboard/')
        return redirect(f'/login/?next=/customer/{page}/')
    return render(request, f'customer/{page}.html')


@ensure_csrf_cookie
def provider_portal_page(request, page):
    if page not in PROVIDER_PAGES:
        return HttpResponseNotFound('Provider page not found.')
    profile = _provider_profile(request, require_approved=False)
    if profile is None:
        return redirect('/provider-login/?provider=1')
    if profile.status != 'Approved' and page != 'verification':
        return redirect('/provider/verification/')
    return render(request, f'provider/{page}.html')


def _json_body(request):
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, JsonResponse({'error': 'Request body must be valid JSON.'}, status=400)
    if not isinstance(data, dict):
        return None, JsonResponse({'error': 'Request body must be a JSON object.'}, status=400)
    return data, None


def _password_reset_user(uidb64, token):
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=user_id, is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None
    if not default_token_generator.check_token(user, token):
        return None
    return user


@require_POST
def request_password_reset_email(request):
    data, error = _json_body(request)
    if error:
        return error
    email = data.get('email')
    account_type = data.get('accountType')
    if not isinstance(email, str) or not isinstance(account_type, str):
        return JsonResponse({'error': 'Enter your email and account type.'}, status=400)
    email = email.strip()
    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({'error': 'Enter a valid email address.'}, status=400)
    if account_type not in {'customer', 'provider'}:
        return JsonResponse({'error': 'Choose a valid account type.'}, status=400)

    account_relation = (
        'customer_profile__isnull'
        if account_type == 'customer'
        else 'provider_profile__isnull'
    )
    user = User.objects.filter(
        email__iexact=email,
        is_active=True,
        **{account_relation: False},
    ).first()
    if user is not None:
        uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        reset_url = request.build_absolute_uri(
            reverse(
                'password_reset_confirm',
                kwargs={'uidb64': uidb64, 'token': token},
            ),
        )
        try:
            EmailMessage(
                subject='Reset your Fixora password',
                body=(
                    f'We received a request to reset the password for your '
                    f'Fixora {account_type} account.\n\n'
                    f'Choose a new password using this one-time link:\n{reset_url}\n\n'
                    f'This link expires in {settings.PASSWORD_RESET_TIMEOUT // 60} '
                    f'minutes. If you did not request a reset, you can ignore this email.'
                ),
                from_email=None,
                to=[user.email],
            ).send(fail_silently=False)
        except (OSError, smtplib.SMTPException):
            logger.exception('Could not send a Fixora password reset email.')
            return JsonResponse(
                {'error': 'We could not send a reset email right now. Please try again later.'},
                status=503,
            )

    return JsonResponse({
        'message': 'If an account matches those details, a password reset link has been sent.',
    }, status=202)


@require_POST
def confirm_password_reset_email(request):
    data, error = _json_body(request)
    if error:
        return error
    uidb64 = data.get('uid')
    token = data.get('token')
    new_password = data.get('newPassword')
    confirm_password = data.get('confirmPassword')
    if not all(
        isinstance(value, str) and value
        for value in (uidb64, token, new_password, confirm_password)
    ):
        return JsonResponse({'error': 'Complete all password reset fields.'}, status=400)
    user = _password_reset_user(uidb64, token)
    if user is None:
        return JsonResponse(
            {'error': 'This password reset link is invalid or has expired. Request a new link.'},
            status=400,
        )
    if new_password != confirm_password:
        return JsonResponse({'error': 'The new passwords do not match.'}, status=400)
    try:
        validate_password(new_password, user=user)
    except ValidationError as validation_error:
        return JsonResponse({'error': ' '.join(validation_error.messages)}, status=400)
    user.set_password(new_password)
    user.save(update_fields=['password'])
    return JsonResponse({'message': 'Password reset successfully. You can now sign in.'})


def _customer_data(user):
    profile = getattr(user, 'customer_profile', None)
    return {
        'id': user.pk,
        'name': user.get_full_name() or user.email,
        'email': user.email,
        'phone': profile.phone if profile else '',
        'alternatePhone': profile.alternate_phone if profile else '',
        'address': profile.default_address if profile else '',
        'savedAddresses': profile.saved_addresses if profile else [],
        'servicePreferences': profile.service_preferences if profile else [],
        'notificationPreferences': profile.notification_preferences if profile else {},
    }


def _provider_data(profile):
    user = profile.user
    return {
        'id': profile.pk,
        'name': user.get_full_name() or user.email,
        'email': user.email,
        'phone': profile.phone,
        'service': profile.service,
        'experience': profile.experience,
        'city': profile.city,
        'about': profile.about,
        'status': profile.status,
        'rating': _provider_rating(profile),
    }


def _provider_rating(profile):
    result = profile.reviews.aggregate(models.Avg('rating'))['rating__avg']
    return round(result, 1) if result is not None else None


def _booking_data(booking, include_otp=False):
    provider = booking.provider
    try:
        payment = booking.payment
    except Payment.DoesNotExist:
        payment = None
    data = {
        'id': f'FX{booking.pk:06d}',
        'bookingPk': booking.pk,
        'serviceId': booking.service_id,
        'serviceName': booking.service_name,
        'category': booking.category,
        'amount': f'₹ {booking.amount:,.0f}',
        'providerName': (
            provider.user.get_full_name() or provider.user.email
            if provider else 'Provider will be assigned'
        ),
        'providerPhone': provider.phone if provider else '',
        'providerEmail': provider.user.email if provider else '',
        'providerRating': _provider_rating(provider) if provider else None,
        'customerName': booking.customer.get_full_name() or booking.customer.email,
        'customerEmail': booking.customer.email,
        'date': booking.date.isoformat(),
        'time': booking.time.strftime('%H:%M'),
        'address': booking.address,
        'description': booking.description,
        'paymentMethod': payment.payment_method if payment else booking.payment_method,
        'paymentStatus': (
            payment.status
            if payment
            else (
                'Pay on Service'
                if booking.payment_method == 'Cash Payment'
                else 'Pending Online Payment'
            )
        ),
        'contactNumber': booking.contact_number,
        'bookingStatus': booking.booking_status,
        'createdAt': booking.created_at.isoformat(),
        'otpVerified': booking.otp_verified,
    }
    if include_otp and booking.booking_status == 'Accepted':
        data['verificationOtp'] = booking.verification_otp
    if hasattr(booking, 'review'):
        data['reviewId'] = booking.review.pk
    return data


def _review_data(review):
    return {
        'id': review.pk,
        'bookingId': f'FX{review.booking_id:06d}',
        'bookingPk': review.booking_id,
        'serviceName': review.booking.service_name,
        'customerName': review.customer.get_full_name() or review.customer.email,
        'providerName': (
            review.provider.user.get_full_name() or review.provider.user.email
            if review.provider else ''
        ),
        'rating': review.rating,
        'text': review.text,
        'createdAt': review.created_at.isoformat(),
    }


def _authenticated_customer(request):
    return (
        request.user.is_authenticated
        and request.session.get('fixora_account_type', 'customer') == 'customer'
        and hasattr(request.user, 'customer_profile')
    )


def _provider_profile(request, require_approved=True):
    if (
        not request.user.is_authenticated
        or request.session.get('fixora_account_type') != 'provider'
    ):
        return None
    try:
        profile = request.user.provider_profile
    except ProviderProfile.DoesNotExist:
        return None
    if require_approved and profile.status != 'Approved':
        return None
    return profile


@require_GET
def service_catalog(request):
    return JsonResponse({'services': SERVICES})


@require_GET
def provider_directory(request):
    service = request.GET.get('service', '').strip()
    city = request.GET.get('city', '').strip()
    if len(service) > 100 or len(city) > 100:
        return JsonResponse(
            {'error': 'Service and city filters must be 100 characters or fewer.'},
            status=400,
        )

    providers = ProviderProfile.objects.filter(
        status='Approved',
    ).exclude(service='').exclude(city='')
    if service:
        matching_service = next(
            (
                item['categoryName']
                for item in SERVICES
                if service.casefold() in {
                    str(item['id']).casefold(),
                    item['name'].casefold(),
                    item['categoryName'].casefold(),
                    item['category'].casefold(),
                }
            ),
            None,
        )
        if matching_service is None:
            return JsonResponse({'error': 'Choose a valid service.'}, status=400)
        providers = providers.filter(service__iexact=matching_service)
    if city:
        providers = providers.filter(city__icontains=city)

    providers = providers.select_related('user').annotate(
        average_rating=Avg('reviews__rating'),
    )
    return JsonResponse({
        'providers': [
            {
                'id': provider.pk,
                'name': provider.user.get_full_name() or provider.user.email,
                'service': provider.service,
                'city': provider.city,
                'experience': provider.experience,
                'about': provider.about,
                'rating': (
                    round(float(provider.average_rating), 1)
                    if provider.average_rating is not None else None
                ),
            }
            for provider in providers
        ],
    })


@require_POST
def register_customer(request):
    data, error = _json_body(request)
    if error:
        return error
    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    phone = str(data.get('phone', '')).strip()
    password = data.get('password', '')
    account_type = data.get('accountType', 'customer')

    if account_type not in {'customer', 'provider'}:
        return JsonResponse({'error': 'Select a valid account type.'}, status=400)
    if not name or len(name) > 150:
        return JsonResponse({'error': 'Enter a name of 1 to 150 characters.'}, status=400)
    if not email or len(email) > 150:
        return JsonResponse({'error': 'Enter a valid email address (maximum 150 characters).'}, status=400)
    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({'error': 'Enter a valid email address.'}, status=400)
    if not phone.isdigit() or len(phone) != 10:
        return JsonResponse({'error': 'Enter a valid 10-digit phone number.'}, status=400)
    if not isinstance(password, str):
        return JsonResponse({'error': 'Enter a valid password.'}, status=400)
    if User.objects.filter(email__iexact=email).exists():
        return JsonResponse({'error': 'An account with this email already exists.'}, status=409)
    try:
        validate_password(password)
    except ValidationError as validation_error:
        return JsonResponse({'error': ' '.join(validation_error.messages)}, status=400)

    try:
        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                first_name=name,
                password=password,
            )
            if account_type == 'provider':
                ProviderProfile.objects.create(user=user, phone=phone)
            else:
                CustomerProfile.objects.create(user=user, phone=phone)
    except IntegrityError:
        return JsonResponse({'error': 'An account with this email already exists.'}, status=409)

    login(request, user)
    request.session['fixora_account_type'] = account_type
    if account_type == 'customer':
        CustomerActivity.objects.create(
            customer=user.customer_profile,
            event_type='login',
        )
    profile_data = (
        _provider_data(user.provider_profile)
        if account_type == 'provider'
        else _customer_data(user)
    )
    return JsonResponse({'user': profile_data, 'accountType': account_type}, status=201)


@require_POST
def login_customer(request):
    data, error = _json_body(request)
    if error:
        return error
    email = str(data.get('email', '')).strip().lower()
    password = data.get('password', '')
    account_type = data.get('accountType', 'customer')
    if account_type not in {'customer', 'provider'}:
        return JsonResponse({'error': 'Select a valid account type.'}, status=400)
    if not email or not isinstance(password, str):
        return JsonResponse({'error': 'Enter your email and password.'}, status=400)
    user = authenticate(request, username=email, password=password)
    if user is None or not user.is_active:
        return JsonResponse({'error': 'Email or password is incorrect.'}, status=400)
    profile = (
        getattr(user, 'provider_profile', None)
        if account_type == 'provider'
        else getattr(user, 'customer_profile', None)
    )
    if profile is None:
        return JsonResponse({'error': f'This account is not registered as a {account_type}.'}, status=403)
    login(request, user)
    request.session['fixora_account_type'] = account_type
    if account_type == 'customer':
        CustomerActivity.objects.create(
            customer=user.customer_profile,
            event_type='login',
        )
    profile_data = _provider_data(profile) if account_type == 'provider' else _customer_data(user)
    return JsonResponse({'user': profile_data, 'accountType': account_type})


@require_POST
def logout_customer(request):
    if (
        request.user.is_authenticated
        and request.session.get('fixora_account_type') == 'customer'
        and hasattr(request.user, 'customer_profile')
    ):
        CustomerActivity.objects.create(
            customer=request.user.customer_profile,
            event_type='logout',
        )
    logout(request)
    return JsonResponse({'ok': True})


@require_GET
def current_customer(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Authentication required.'}, status=401)
    account_type = request.session.get('fixora_account_type', 'customer')
    profile = getattr(request.user, 'provider_profile', None)
    if account_type == 'provider' and profile is None:
        return JsonResponse({'error': 'Provider profile not found.'}, status=403)
    if account_type == 'customer' and not hasattr(request.user, 'customer_profile'):
        return JsonResponse({'error': 'Customer profile not found.'}, status=403)
    return JsonResponse({
        'user': _provider_data(profile) if account_type == 'provider' else _customer_data(request.user),
        'accountType': account_type,
    })


@require_http_methods(['GET', 'POST'])
def booking_collection(request):
    if not _authenticated_customer(request):
        return JsonResponse({'error': 'Please log in as a customer to manage bookings.'}, status=401)
    if request.method == 'GET':
        bookings = Booking.objects.filter(customer=request.user).select_related(
            'customer', 'provider__user', 'payment',
        ).prefetch_related('review')
        return JsonResponse({
            'bookings': [_booking_data(item, include_otp=True) for item in bookings],
        })

    data, error = _json_body(request)
    if error:
        return error
    try:
        service_id = int(data.get('serviceId'))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Select a valid service.'}, status=400)
    service = SERVICES_BY_ID.get(service_id)
    if service is None:
        return JsonResponse({'error': 'Select a valid service.'}, status=400)
    try:
        booking_date = date.fromisoformat(str(data.get('date', '')))
        booking_time = time.fromisoformat(str(data.get('time', '')))
    except ValueError:
        return JsonResponse({'error': 'Enter a valid booking date and time.'}, status=400)
    if booking_date < timezone.localdate():
        return JsonResponse({'error': 'Booking date cannot be in the past.'}, status=400)
    if (
        booking_date == timezone.localdate()
        and booking_time <= timezone.localtime().time()
    ):
        return JsonResponse({'error': 'Choose a future time for today.'}, status=400)
    contact_number = str(data.get('contactNumber', '')).strip()
    address = str(data.get('address', '')).strip()
    description = str(data.get('description', '')).strip()
    payment_method = str(data.get('paymentMethod', '')).strip()
    allowed_methods = {choice[0] for choice in Booking.PAYMENT_METHODS}
    if not contact_number.isdigit() or len(contact_number) != 10:
        return JsonResponse({'error': 'Enter a valid 10-digit contact number.'}, status=400)
    if not address or len(address) > 255:
        return JsonResponse({'error': 'Enter a service address (maximum 255 characters).'}, status=400)
    if not description or len(description) > 2000:
        return JsonResponse({'error': 'Describe your requirement (maximum 2000 characters).'}, status=400)
    if payment_method not in allowed_methods:
        return JsonResponse({'error': 'Choose a valid payment method.'}, status=400)
    amount = Decimal(service['price'])
    with transaction.atomic():
        booking = Booking.objects.create(
            customer=request.user,
            service_id=service['id'],
            service_name=service['name'],
            category=service['categoryName'],
            amount=amount,
            date=booking_date,
            time=booking_time,
            contact_number=contact_number,
            address=address,
            description=description,
            payment_method=payment_method,
        )
        Payment.objects.create(
            booking=booking,
            amount=amount,
            payment_method=payment_method,
            status=(
                'Pay on Service'
                if payment_method == 'Cash Payment'
                else 'Pending Online Payment'
            ),
        )
    return JsonResponse({'booking': _booking_data(booking)}, status=201)


@require_http_methods(['DELETE'])
def booking_detail(request, booking_id):
    if not _authenticated_customer(request):
        return JsonResponse({'error': 'Please log in as a customer to manage bookings.'}, status=401)
    booking = Booking.objects.filter(pk=booking_id, customer=request.user).first()
    if booking is None:
        return JsonResponse({'error': 'Booking not found.'}, status=404)
    if booking.booking_status not in {'Pending', 'Cancelled', 'Rejected'}:
        return JsonResponse(
            {'error': 'Only pending or closed bookings can be deleted.'},
            status=400,
        )
    booking.delete()
    return JsonResponse({'ok': True})


@require_POST
def cancel_booking(request, booking_id):
    if not _authenticated_customer(request):
        return JsonResponse({'error': 'Please log in as a customer to manage bookings.'}, status=401)
    booking = Booking.objects.filter(pk=booking_id, customer=request.user).first()
    if booking is None:
        return JsonResponse({'error': 'Booking not found.'}, status=404)
    if booking.booking_status != 'Pending':
        return JsonResponse({'error': 'Only pending bookings can be cancelled.'}, status=400)
    booking.booking_status = 'Cancelled'
    booking.save(update_fields=['booking_status'])
    return JsonResponse({'booking': _booking_data(booking)})


@require_http_methods(['GET', 'PATCH'])
def customer_profile(request):
    if not _authenticated_customer(request):
        return JsonResponse({'error': 'Please log in as a customer.'}, status=401)
    profile = request.user.customer_profile
    if request.method == 'GET':
        return JsonResponse({'user': _customer_data(request.user)})
    data, error = _json_body(request)
    if error:
        return error
    name = str(data.get('name', '')).strip()
    phone = str(data.get('phone', '')).strip()
    alternate_phone = str(data.get('alternatePhone', profile.alternate_phone)).strip()
    address = str(data.get('address', '')).strip()
    saved_addresses = data.get('savedAddresses', profile.saved_addresses)
    service_preferences = data.get('servicePreferences', profile.service_preferences)
    notification_preferences = data.get(
        'notificationPreferences',
        profile.notification_preferences,
    )
    if not name or len(name) > 150:
        return JsonResponse({'error': 'Enter a name of 1 to 150 characters.'}, status=400)
    if not phone.isdigit() or len(phone) != 10:
        return JsonResponse({'error': 'Enter a valid 10-digit phone number.'}, status=400)
    if alternate_phone and (
        not alternate_phone.isdigit() or len(alternate_phone) != 10
    ):
        return JsonResponse({'error': 'Enter a valid 10-digit alternate phone number or leave it blank.'}, status=400)
    if len(address) > 255:
        return JsonResponse({'error': 'Address must be 255 characters or fewer.'}, status=400)
    if (
        not isinstance(saved_addresses, list)
        or len(saved_addresses) > 20
        or any(
            not isinstance(item, str) or not item.strip() or len(item.strip()) > 255
            for item in saved_addresses
        )
    ):
        return JsonResponse({'error': 'Saved addresses must contain up to 20 non-empty addresses of 255 characters or fewer.'}, status=400)
    service_names = {item['categoryName']: item['categoryName'] for item in SERVICES}
    service_names_by_casefold = {
        name.casefold(): name for name in service_names
    }
    if (
        not isinstance(service_preferences, list)
        or any(
            not isinstance(item, str)
            or item.strip().casefold() not in service_names_by_casefold
            for item in service_preferences
        )
    ):
        return JsonResponse({'error': 'Choose valid home-service preferences.'}, status=400)
    service_preferences = list(dict.fromkeys(
        service_names_by_casefold[item.strip().casefold()]
        for item in service_preferences
    ))
    allowed_notification_preferences = {
        'email',
        'sms',
        'booking_updates',
        'promotions',
    }
    if (
        not isinstance(notification_preferences, dict)
        or any(
            key not in allowed_notification_preferences
            or not isinstance(value, bool)
            for key, value in notification_preferences.items()
        )
    ):
        return JsonResponse({'error': 'Notification preferences must use supported options with true or false values.'}, status=400)
    request.user.first_name = name
    request.user.save(update_fields=['first_name'])
    profile.phone = phone
    profile.alternate_phone = alternate_phone
    profile.default_address = address
    profile.saved_addresses = [item.strip() for item in saved_addresses]
    profile.service_preferences = service_preferences
    profile.notification_preferences = notification_preferences
    profile.save(update_fields=[
        'phone',
        'alternate_phone',
        'default_address',
        'saved_addresses',
        'service_preferences',
        'notification_preferences',
    ])
    return JsonResponse({'user': _customer_data(request.user)})


@require_POST
def customer_change_password(request):
    if not _authenticated_customer(request):
        return JsonResponse({'error': 'Please log in as a customer.'}, status=401)
    data, error = _json_body(request)
    if error:
        return error
    current_password = data.get('currentPassword')
    new_password = data.get('newPassword')
    confirm_password = data.get('confirmPassword')
    if not all(
        isinstance(value, str) and value
        for value in (current_password, new_password, confirm_password)
    ):
        return JsonResponse({'error': 'Enter your current password and the new password twice.'}, status=400)
    if not request.user.check_password(current_password):
        return JsonResponse({'error': 'Your current password is incorrect.'}, status=400)
    if new_password != confirm_password:
        return JsonResponse({'error': 'The new passwords do not match.'}, status=400)
    try:
        validate_password(new_password, user=request.user)
    except ValidationError as validation_error:
        return JsonResponse({'error': ' '.join(validation_error.messages)}, status=400)
    request.user.set_password(new_password)
    request.user.save(update_fields=['password'])
    update_session_auth_hash(request, request.user)
    return JsonResponse({'ok': True})


@require_GET
def customer_payments(request):
    if not _authenticated_customer(request):
        return JsonResponse({'error': 'Please log in as a customer.'}, status=401)
    payments = Payment.objects.filter(
        booking__customer=request.user,
    ).select_related('booking')
    rows = [{
        'bookingId': f'FX{payment.booking_id:06d}',
        'amount': f'₹ {payment.amount:,.0f}',
        'paymentMethod': payment.payment_method,
        'paymentStatus': payment.status,
        'bookingStatus': payment.booking.booking_status,
    } for payment in payments]
    return JsonResponse({
        'payments': rows,
        'onlineCount': sum(row['paymentMethod'] != 'Cash Payment' for row in rows),
        'cashCount': sum(row['paymentMethod'] == 'Cash Payment' for row in rows),
        'walletBalance': '₹0',
    })


@require_http_methods(['GET', 'POST'])
def customer_reviews(request):
    if not _authenticated_customer(request):
        return JsonResponse({'error': 'Please log in as a customer.'}, status=401)
    if request.method == 'GET':
        reviews = Review.objects.filter(customer=request.user).select_related(
            'booking', 'provider__user',
        )
        return JsonResponse({'reviews': [_review_data(review) for review in reviews]})
    data, error = _json_body(request)
    if error:
        return error
    try:
        booking_id = int(data.get('bookingPk'))
        rating = int(data.get('rating'))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Select a booking and a rating from 1 to 5.'}, status=400)
    text = str(data.get('text', '')).strip()
    if rating not in range(1, 6):
        return JsonResponse({'error': 'Rating must be between 1 and 5.'}, status=400)
    if not text or len(text) > 2000:
        return JsonResponse({'error': 'Enter a review of 1 to 2000 characters.'}, status=400)
    booking = Booking.objects.filter(
        pk=booking_id,
        customer=request.user,
        booking_status='Completed',
    ).select_related('provider').first()
    if booking is None:
        return JsonResponse({'error': 'Only completed bookings can be reviewed.'}, status=400)
    if Review.objects.filter(booking=booking).exists():
        return JsonResponse({'error': 'This booking already has a review.'}, status=409)
    review = Review.objects.create(
        booking=booking,
        customer=request.user,
        provider=booking.provider,
        rating=rating,
        text=text,
    )
    return JsonResponse({'review': _review_data(review)}, status=201)


def _provider_service_id(profile):
    service_name = profile.service.strip().casefold()
    for service in SERVICES:
        if service_name in {
            str(service['id']).casefold(),
            service['name'].casefold(),
            service['categoryName'].casefold(),
            service['category'].casefold(),
        }:
            return service['id']
    if service_name in {'cleaner', 'house cleaner'}:
        return SERVICES_BY_ID[5]['id']
    return None


def _matching_provider_bookings(profile):
    service_id = _provider_service_id(profile)
    if service_id is None:
        return Booking.objects.none()
    return Booking.objects.filter(
        service_id=service_id,
    ).filter(
        models.Q(provider=profile)
        | models.Q(provider__isnull=True, booking_status='Pending')
    )


@require_http_methods(['GET', 'PATCH'])
def provider_portal_api(request):
    profile = _provider_profile(request, require_approved=False)
    if profile is None:
        return JsonResponse({'error': 'Please sign in with a provider account.'}, status=401)
    if request.method == 'PATCH':
        data, error = _json_body(request)
        if error:
            return error
        service = str(data.get('service', '')).strip()
        city = str(data.get('city', '')).strip()
        experience = str(data.get('experience', '')).strip()
        about = str(data.get('about', '')).strip()
        phone = str(data.get('phone', '')).strip()
        if not service or service not in {item['categoryName'] for item in SERVICES}:
            return JsonResponse({'error': 'Choose a valid service.'}, status=400)
        if not city or len(city) > 100:
            return JsonResponse({'error': 'Enter a city (maximum 100 characters).'}, status=400)
        if not experience or len(experience) > 50:
            return JsonResponse({'error': 'Enter your experience.'}, status=400)
        if not about or len(about) > 2000:
            return JsonResponse({'error': 'Enter a work summary (maximum 2000 characters).'}, status=400)
        if not phone.isdigit() or len(phone) != 10:
            return JsonResponse({'error': 'Enter a valid 10-digit phone number.'}, status=400)
        if profile.status == 'Approved' and service != profile.service:
            return JsonResponse({
                'error': 'Approved providers cannot change their service. Contact an administrator to update it.',
            }, status=403)
        profile.service = service
        profile.city = city
        profile.experience = experience
        profile.about = about
        profile.phone = phone
        profile.save(update_fields=['service', 'city', 'experience', 'about', 'phone'])
        if profile.status == 'Rejected':
            profile.status = 'Pending review'
            profile.save(update_fields=['status'])
        return JsonResponse({'provider': _provider_data(profile)})

    bookings = []
    if profile.status == 'Approved':
        bookings = list(_matching_provider_bookings(profile).select_related(
            'customer', 'provider__user',
        ).prefetch_related('review'))
    return JsonResponse({
        'provider': _provider_data(profile),
        'bookings': [_booking_data(item) for item in bookings],
        'reviews': [
            _review_data(review)
            for review in Review.objects.filter(provider=profile).select_related(
                'booking', 'customer', 'provider__user',
            )
        ],
    })


@require_POST
def provider_booking_action(request, booking_id):
    profile = _provider_profile(request)
    if profile is None:
        return JsonResponse({'error': 'Your provider account is awaiting approval.'}, status=403)
    data, error = _json_body(request)
    if error:
        return error
    action = data.get('action')

    with transaction.atomic():
        booking = Booking.objects.select_for_update().filter(
            pk=booking_id,
            service_id=_provider_service_id(profile),
        ).select_related('customer', 'provider__user').first()
        if booking is None:
            return JsonResponse({'error': 'Service request not found.'}, status=404)

        if action == 'Accepted':
            if booking.booking_status != 'Pending' or booking.provider_id is not None:
                return JsonResponse({'error': 'This request is no longer available.'}, status=409)
            booking.provider = profile
            booking.booking_status = 'Accepted'
            booking.verification_otp = f'{secrets.randbelow(1_000_000):06d}'
            booking.verified_otp_hash = ''
            booking.otp_verified = False
            booking.otp_verified_at = None
            booking.save(update_fields=[
                'provider', 'booking_status', 'verification_otp',
                'verified_otp_hash', 'otp_verified', 'otp_verified_at',
            ])
        elif action == 'Rejected':
            if booking.booking_status != 'Pending' or booking.provider_id is not None:
                return JsonResponse({'error': 'This request is no longer available.'}, status=409)
            booking.booking_status = 'Rejected'
            booking.save(update_fields=['booking_status'])
        elif action == 'Completed':
            if booking.provider_id != profile.pk or booking.booking_status != 'Accepted':
                return JsonResponse({'error': 'Only your accepted bookings can be completed.'}, status=400)
            entered_otp = str(data.get('otp', '')).strip()
            if not entered_otp or not secrets.compare_digest(
                entered_otp,
                booking.verification_otp,
            ):
                return JsonResponse({'error': 'The service verification code is incorrect.'}, status=400)
            booking.booking_status = 'Completed'
            booking.verified_otp_hash = make_password(entered_otp)
            booking.otp_verified = True
            booking.otp_verified_at = timezone.now()
            booking.verification_otp = ''
            booking.save(update_fields=[
                'booking_status', 'verified_otp_hash', 'otp_verified',
                'otp_verified_at', 'verification_otp',
            ])
        else:
            return JsonResponse({'error': 'Select a valid booking action.'}, status=400)

    return JsonResponse({'booking': _booking_data(booking)})


@require_GET
def provider_profile(request):
    profile = _provider_profile(request, require_approved=False)
    if profile is None:
        return JsonResponse({'error': 'Please sign in with a provider account.'}, status=401)
    return JsonResponse({'provider': _provider_data(profile)})


@require_POST
def apply_as_provider(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Sign in before submitting a provider application.'}, status=401)
    is_customer = _authenticated_customer(request)
    if not is_customer and not (
        request.session.get('fixora_account_type') == 'provider'
        and hasattr(request.user, 'provider_profile')
    ):
        return JsonResponse({'error': 'Use a customer or provider account to apply.'}, status=403)
    data, error = _json_body(request)
    if error:
        return error
    service = str(data.get('service', '')).strip()
    city = str(data.get('city', '')).strip()
    experience = str(data.get('experience', '')).strip()
    about = str(data.get('about', '')).strip()
    phone = str(data.get('phone', '')).strip()
    if service not in {item['categoryName'] for item in SERVICES}:
        return JsonResponse({'error': 'Choose a valid service.'}, status=400)
    if not city or len(city) > 100:
        return JsonResponse({'error': 'Enter a city (maximum 100 characters).'}, status=400)
    if not experience or len(experience) > 50:
        return JsonResponse({'error': 'Enter your experience.'}, status=400)
    if not about or len(about) > 2000:
        return JsonResponse({'error': 'Enter a work summary (maximum 2000 characters).'}, status=400)
    if not phone.isdigit() or len(phone) != 10:
        return JsonResponse({'error': 'Enter a valid 10-digit phone number.'}, status=400)
    profile, created = ProviderProfile.objects.get_or_create(
        user=request.user,
        defaults={'phone': phone},
    )
    if not created and profile.status == 'Approved':
        return JsonResponse({'error': 'Your provider account is already approved.'}, status=409)
    profile.service = service
    profile.city = city
    profile.experience = experience
    profile.about = about
    profile.phone = phone
    profile.status = 'Pending review'
    profile.save()
    request.session['fixora_account_type'] = 'provider'
    return JsonResponse({'provider': _provider_data(profile)}, status=201 if created else 200)

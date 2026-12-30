import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.contrib.staticfiles import finders
from django.core import mail
from django.test import Client, TestCase
from django.test.utils import override_settings
from django.utils import timezone

from .admin import ProviderProfileAdmin, fixora_admin_site
from .models import (
    Booking,
    CustomerActivity,
    CustomerProfile,
    Payment,
    ProviderProfile,
    Review,
)


class BookingApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='customer@example.com',
            email='customer@example.com',
            first_name='Test Customer',
            password='SecureTestPassword42!',
        )
        CustomerProfile.objects.create(user=self.user, phone='9876543210')
        self.other_user = get_user_model().objects.create_user(
            username='other@example.com',
            email='other@example.com',
            password='SecureTestPassword42!',
        )
        CustomerProfile.objects.create(user=self.other_user, phone='9876543211')

    def create_booking(self, **overrides):
        payload = {
            'serviceId': 1,
            'date': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'time': '10:30',
            'contactNumber': '9876543210',
            'address': '12 Main Street',
            'description': 'Repair a leaking kitchen tap.',
            'paymentMethod': 'Cash Payment',
        }
        payload.update(overrides)
        return self.client.post(
            '/api/bookings/',
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_admin_dashboard_shows_quick_links(self):
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save(update_fields=['is_staff', 'is_superuser'])
        self.client.force_login(self.user)

        response = self.client.get('/admin/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['booking_dashboard_stats']['total'], 0)
        self.assertEqual(response.context['pending_provider_count'], 0)
        self.assertEqual(response.context['customer_profile_count'], 2)
        for path in (
            '/admin/booking/booking/',
            '/admin/booking/providerprofile/',
            '/admin/booking/customerprofile/',
            '/admin/booking/review/',
        ):
            self.assertContains(response, f'href="{path}"')

    def test_admin_dashboard_shows_live_booking_and_provider_queues(self):
        Booking.objects.create(
            customer=self.user,
            service_id=1,
            service_name='Tap repair',
            category='Plumbing',
            amount=Decimal('100.00'),
            date=timezone.localdate(),
            time='10:00',
            contact_number='9876543210',
            address='12 Main Street',
            description='Repair a leaking tap.',
            payment_method='Cash Payment',
            booking_status='Pending',
        )
        Booking.objects.create(
            customer=self.user,
            service_id=2,
            service_name='AC repair',
            category='Appliance repair',
            amount=Decimal('200.00'),
            date=timezone.localdate(),
            time='11:00',
            contact_number='9876543210',
            address='12 Main Street',
            description='Service the AC.',
            payment_method='UPI',
            booking_status='Completed',
        )
        ProviderProfile.objects.create(
            user=self.other_user,
            phone='9876543211',
            service='Plumbing',
            city='Pune',
            status='Pending review',
        )
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save(update_fields=['is_staff', 'is_superuser'])
        self.client.force_login(self.user)

        response = self.client.get('/admin/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['booking_dashboard_stats'],
            {'total': 2, 'pending': 1, 'completed': 1},
        )
        self.assertEqual(response.context['pending_provider_count'], 1)
        self.assertContains(response, 'Tap repair')
        self.assertContains(response, 'AC repair')
        self.assertContains(response, 'Pune')

    def test_admin_login_page_renders_with_custom_theme(self):
        response = self.client.get('/admin/login/')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="login-form"')
        self.assertContains(response, 'css/admin/fixora-admin.css')

    def test_service_catalog_is_available(self):
        response = self.client.get('/api/services/')
        self.assertEqual(response.status_code, 200)
        services = response.json()['services']
        self.assertEqual(len(services), 12)
        self.assertEqual(len({service['id'] for service in services}), 12)
        self.assertTrue({
            'Carpentry',
            'Pest Control',
            'Water Purifier Service',
            'Locksmith',
            'Gardening',
            'Deep Cleaning',
        }.issubset({service['categoryName'] for service in services}))

    def test_booking_requires_authentication(self):
        response = self.create_booking()
        self.assertEqual(response.status_code, 401)

    def test_create_booking_uses_server_price_and_is_customer_scoped(self):
        self.client.force_login(self.user)
        response = self.create_booking(price=1, amount=1)

        self.assertEqual(response.status_code, 201)
        booking = Booking.objects.get()
        self.assertEqual(booking.amount, Decimal('299'))
        self.assertEqual(booking.payment_method, 'Cash Payment')
        payment = Payment.objects.get(booking=booking)
        self.assertEqual(payment.amount, Decimal('299'))
        self.assertEqual(payment.payment_method, 'Cash Payment')
        self.assertEqual(payment.status, 'Pay on Service')
        self.assertEqual(response.json()['booking']['serviceName'], 'Plumbing')
        self.assertEqual(response.json()['booking']['paymentStatus'], 'Pay on Service')

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get('/api/bookings/').json()['bookings'], [])

    def test_booking_rejects_past_dates_and_unknown_services(self):
        self.client.force_login(self.user)
        yesterday = timezone.localdate() - timedelta(days=1)

        self.assertEqual(
            self.create_booking(date=yesterday.isoformat()).status_code,
            400,
        )
        self.assertEqual(self.create_booking(serviceId=999).status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)

    def test_booking_rejects_past_time_for_today(self):
        self.client.force_login(self.user)
        past_time = (timezone.localtime() - timedelta(minutes=1)).time().strftime('%H:%M')

        response = self.create_booking(
            date=timezone.localdate().isoformat(),
            time=past_time,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('future time', response.json()['error'])
        self.assertEqual(Booking.objects.count(), 0)

    def test_customer_can_cancel_and_delete_only_their_pending_booking(self):
        booking = Booking.objects.create(
            customer=self.user,
            service_id=1,
            service_name='Plumbing',
            category='Plumbing',
            amount=Decimal('299'),
            date=timezone.localdate() + timedelta(days=1),
            time='10:30',
            contact_number='9876543210',
            address='12 Main Street',
            description='Repair a leaking kitchen tap.',
            payment_method='Cash Payment',
        )

        self.client.force_login(self.other_user)
        self.assertEqual(
            self.client.post(f'/api/bookings/{booking.pk}/cancel/').status_code,
            404,
        )
        self.client.force_login(self.user)
        self.assertEqual(
            self.client.post(f'/api/bookings/{booking.pk}/cancel/').status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f'/api/bookings/{booking.pk}/cancel/').status_code,
            400,
        )
        self.assertEqual(
            self.client.delete(f'/api/bookings/{booking.pk}/').status_code,
            200,
        )
        self.assertFalse(Booking.objects.filter(pk=booking.pk).exists())


class CustomerAuthApiTests(TestCase):
    def test_customer_registration_enforces_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.get('/register/')
        csrf_token = client.cookies['csrftoken'].value
        payload = json.dumps({
            'name': 'New Customer',
            'email': 'csrf@example.com',
            'phone': '9876543210',
            'password': 'SecureTestPassword42!',
        })

        rejected = client.post(
            '/api/auth/register/',
            data=payload,
            content_type='application/json',
        )
        self.assertEqual(rejected.status_code, 403)

        accepted = client.post(
            '/api/auth/register/',
            data=payload,
            content_type='application/json',
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(accepted.status_code, 201)

    def test_registration_rejects_invalid_email(self):
        response = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'name': 'New Customer',
                'email': 'not-an-email',
                'phone': '9876543210',
                'password': 'SecureTestPassword42!',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(get_user_model().objects.count(), 0)

    def test_customer_can_register_login_and_logout(self):
        registration = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'name': 'New Customer',
                'email': 'new@example.com',
                'phone': '9876543210',
                'password': 'SecureTestPassword42!',
            }),
            content_type='application/json',
        )

        self.assertEqual(registration.status_code, 201)
        self.assertEqual(registration.json()['user']['email'], 'new@example.com')
        self.assertEqual(CustomerProfile.objects.get().phone, '9876543210')
        self.assertEqual(
            list(CustomerActivity.objects.values_list('event_type', flat=True)),
            ['login'],
        )
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 200)
        self.client.post('/api/auth/logout/')
        self.assertEqual(
            list(CustomerActivity.objects.values_list('event_type', flat=True)),
            ['logout', 'login'],
        )
        login = self.client.post(
            '/api/auth/login/',
            data=json.dumps({
                'email': 'new@example.com',
                'password': 'SecureTestPassword42!',
            }),
            content_type='application/json',
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 200)
        self.assertEqual(
            list(CustomerActivity.objects.values_list('event_type', flat=True)),
            ['login', 'logout', 'login'],
        )

    def test_provider_registration_creates_an_unapproved_provider_account(self):
        response = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'name': 'New Provider',
                'email': 'provider@example.com',
                'phone': '9876543210',
                'password': 'SecureTestPassword42!',
                'accountType': 'provider',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['accountType'], 'provider')
        self.assertEqual(
            ProviderProfile.objects.get().status,
            'Pending review',
        )
        self.assertEqual(
            self.client.get('/api/auth/me/').json()['accountType'],
            'provider',
        )

        self.client.post('/api/auth/logout/')
        provider_login = self.client.post(
            '/api/auth/login/',
            data=json.dumps({
                'email': 'provider@example.com',
                'password': 'SecureTestPassword42!',
                'accountType': 'provider',
            }),
            content_type='application/json',
        )
        self.assertEqual(provider_login.status_code, 200)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='reset-customer@example.com',
            email='reset-customer@example.com',
            password='OriginalSecurePassword42!',
        )
        CustomerProfile.objects.create(user=self.user, phone='9876543210')

    def request_reset(self, email=None, account_type='customer'):
        return self.client.post(
            '/api/auth/password-reset/request/',
            data=json.dumps({
                'email': email or self.user.email,
                'accountType': account_type,
            }),
            content_type='application/json',
        )

    def test_login_pages_do_not_link_to_password_reset(self):
        for url in ('/login/', '/provider-login/'):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertNotContains(response, 'href="/password-reset/"')
                self.assertNotContains(response, 'Forgot password?')

    def test_customer_can_reset_password_from_one_time_email_link(self):
        response = self.request_reset()
        self.assertEqual(response.status_code, 202)
        self.assertIn('If an account matches', response.json()['message'])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

        reset_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://')
        )
        reset_path = urlsplit(reset_url).path
        confirmation = self.client.get(reset_path)
        self.assertEqual(confirmation.status_code, 200)
        self.assertContains(confirmation, 'id="confirmResetForm"')

        uidb64, token = reset_path.strip('/').split('/')[-2:]
        changed = self.client.post(
            '/api/auth/password-reset/confirm/',
            data=json.dumps({
                'uid': uidb64,
                'token': token,
                'newPassword': 'ReplacementSecurePassword73!',
                'confirmPassword': 'ReplacementSecurePassword73!',
            }),
            content_type='application/json',
        )
        self.assertEqual(changed.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('ReplacementSecurePassword73!'))

        reused = self.client.post(
            '/api/auth/password-reset/confirm/',
            data=json.dumps({
                'uid': uidb64,
                'token': token,
                'newPassword': 'AnotherReplacementPassword73!',
                'confirmPassword': 'AnotherReplacementPassword73!',
            }),
            content_type='application/json',
        )
        self.assertEqual(reused.status_code, 400)

    def test_unknown_email_gets_generic_response_without_sending_email(self):
        response = self.request_reset(email='missing@example.com')
        self.assertEqual(response.status_code, 202)
        self.assertIn('If an account matches', response.json()['message'])
        self.assertEqual(mail.outbox, [])

    def test_password_reset_request_enforces_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.get('/password-reset/')
        rejected = client.post(
            '/api/auth/password-reset/request/',
            data=json.dumps({
                'email': self.user.email,
                'accountType': 'customer',
            }),
            content_type='application/json',
        )
        self.assertEqual(rejected.status_code, 403)

        accepted = client.post(
            '/api/auth/password-reset/request/',
            data=json.dumps({
                'email': self.user.email,
                'accountType': 'customer',
            }),
            content_type='application/json',
            HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value,
        )
        self.assertEqual(accepted.status_code, 202)

    def test_mail_delivery_error_is_reported_and_logged(self):
        with patch(
            'booking.views.EmailMessage.send',
            side_effect=OSError('mail server unavailable'),
        ):
            with self.assertLogs('booking.views', level='ERROR'):
                response = self.request_reset()
        self.assertEqual(response.status_code, 503)
        self.assertIn('could not send a reset email', response.json()['error'])

    def test_reset_requires_matching_and_valid_password(self):
        self.request_reset()
        reset_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://')
        )
        uidb64, token = urlsplit(reset_url).path.strip('/').split('/')[-2:]
        payload = {'uid': uidb64, 'token': token}

        mismatch = self.client.post(
            '/api/auth/password-reset/confirm/',
            data=json.dumps({
                **payload,
                'newPassword': 'ReplacementSecurePassword73!',
                'confirmPassword': 'DifferentSecurePassword73!',
            }),
            content_type='application/json',
        )
        self.assertEqual(mismatch.status_code, 400)

        weak = self.client.post(
            '/api/auth/password-reset/confirm/',
            data=json.dumps({
                **payload,
                'newPassword': '123',
                'confirmPassword': '123',
            }),
            content_type='application/json',
        )
        self.assertEqual(weak.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('OriginalSecurePassword42!'))

    def test_invalid_reset_link_is_rejected(self):
        response = self.client.get('/password-reset/999999/invalid-token/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'invalid or has expired')
        self.assertNotContains(response, 'id="confirmResetForm"')

    def test_expired_reset_link_does_not_show_password_form(self):
        self.request_reset()
        reset_url = next(
            line for line in mail.outbox[0].body.splitlines()
            if line.startswith('http://')
        )
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            response = self.client.get(urlsplit(reset_url).path)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'invalid or has expired')
        self.assertNotContains(response, 'id="confirmResetForm"')

    def test_provider_can_request_password_reset(self):
        provider_user = get_user_model().objects.create_user(
            username='reset-provider@example.com',
            email='reset-provider@example.com',
            password='OriginalSecurePassword42!',
        )
        ProviderProfile.objects.create(
            user=provider_user,
            phone='9876543211',
            service='Plumbing',
        )
        response = self.request_reset(
            email=provider_user.email,
            account_type='provider',
        )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [provider_user.email])


class BookingPageTests(TestCase):
    def login_customer_page(self):
        user = get_user_model().objects.create_user(
            username='page-customer@example.com',
            email='page-customer@example.com',
            password='SecureTestPassword42!',
        )
        CustomerProfile.objects.create(user=user, phone='9876543210')
        self.client.force_login(user)
        session = self.client.session
        session['fixora_account_type'] = 'customer'
        session.save()

    def test_customer_flow_pages_render_with_static_assets_and_csrf_cookie(self):
        for url, script in (
            ('/', '/static/js/home.js'),
            ('/services/', '/static/js/services.js'),
            ('/bookings/', '/static/js/bookings.js'),
            ('/login/', '/static/js/auth-pages.js'),
            ('/password-reset/', '/static/js/password-reset.js?v=1'),
            ('/register/', '/static/js/auth-pages.js'),
            ('/provider-login/', '/static/js/auth-pages.js'),
            ('/provider-register/', '/static/js/auth-pages.js'),
            ('/become-provider/', '/static/provider/provider.js'),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, script)
                self.assertIn('csrftoken', response.cookies)

    def test_customer_auth_forms_use_server_account_type(self):
        self.assertContains(
            self.client.get('/login/'),
            'data-auth-api="customer"',
        )
        self.assertContains(
            self.client.get('/register/'),
            'data-auth-api="customer"',
        )

    def test_customer_and_provider_auth_pages_show_role_switch_and_password_guidance(self):
        auth_pages = (
            ('/login/', 'Customer account', 'href="/provider-login/?provider=1"'),
            ('/register/', 'Customer account', 'href="/provider-register/?provider=1"'),
            ('/provider-login/', 'Provider account', 'href="/login/"'),
            ('/provider-register/', 'Provider account', 'href="/register/"'),
        )
        for url, role, alternate_account in auth_pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, role)
                self.assertContains(response, 'aria-label="Choose account type"')
                self.assertContains(response, alternate_account)
                self.assertContains(response, 'aria-live="polite"')
                if 'register' in url:
                    self.assertContains(response, 'data-password-strength')
                    self.assertContains(response, 'Password strength:')

    def test_customer_dashboard_has_home_and_booking_shortcuts(self):
        self.login_customer_page()
        response = self.client.get('/customer/dashboard/')
        self.assertContains(response, 'href="/customer/home/">Home</a>')
        self.assertContains(response, 'href="/customer/my-bookings/"')
        self.assertContains(response, 'href="/customer/services/"')

    def test_customer_and_provider_portal_pages_require_their_account_type(self):
        customer_response = self.client.get('/customer/dashboard/')
        self.assertRedirects(
            customer_response,
            '/login/?next=/customer/dashboard/',
        )

        provider_response = self.client.get('/provider/dashboard/')
        self.assertRedirects(
            provider_response,
            '/provider-login/?provider=1',
        )

    def test_customer_bookings_page_has_receipt_column(self):
        self.login_customer_page()
        response = self.client.get('/customer/my-bookings/')
        self.assertContains(response, '<th>Receipt</th>')
        self.assertContains(response, 'id="customerReceiptModal"')
        self.assertContains(response, 'id="downloadCustomerReceipt"')
        self.assertContains(response, '/static/customer/customer-portal.js')

    def test_customer_profile_page_exposes_additional_profile_preferences(self):
        self.login_customer_page()
        response = self.client.get('/customer/profile/')
        self.assertContains(response, 'profileAlternatePhone')
        self.assertContains(response, 'profileSavedAddresses')
        self.assertContains(response, 'data-service-preference')
        self.assertContains(response, 'data-notification-preference="booking_updates"')

    def test_customer_home_and_services_pages_require_customer_session(self):
        response = self.client.get('/customer/home/')
        self.assertRedirects(response, '/login/?next=/customer/home/')
        response = self.client.get('/customer/services/')
        self.assertRedirects(response, '/login/?next=/customer/services/')

        user = get_user_model().objects.create_user(
            username='customer-pages@example.com',
            email='customer-pages@example.com',
            password='SecureTestPassword42!',
        )
        CustomerProfile.objects.create(user=user, phone='9876543210')
        self.client.force_login(user)
        session = self.client.session
        session['fixora_account_type'] = 'customer'
        session.save()

        home = self.client.get('/customer/home/')
        self.assertEqual(home.status_code, 200)
        self.assertTemplateUsed(home, 'customer/customerhome.html')
        self.assertNotContains(home, 'footer-provider-walkway')
        for expected in (
            'Home care, <span>made easier.</span>',
            'action="/customer/services/"',
            'name="service"',
            'name="location"',
            'href="/customer/dashboard/"',
            'href="/customer/my-bookings/"',
            'href="/customer/track-service/"',
            'href="/customer/services/?service=Electrician"',
            'href="/customer/services/?service=Plumbing"',
            'href="/customer/profile/"',
            'href="/customer/reviews-ratings/"',
            'href="mailto:support@fixora.com"',
            'aria-label="Popular home services"',
            'href="/customer/services/?service=AC+Repair"',
            'class="navbar-nav mx-auto site-nav-links"',
            'href="/customer/home/">Home</a>',
            'href="/customer/services/">Services</a>',
            'href="/customer/my-bookings/">Bookings</a>',
        ):
            with self.subTest(expected=expected):
                self.assertContains(home, expected)
        self.assertNotContains(home, 'href="/about-us/">About Us</a>')
        self.assertNotContains(home, 'href="/contact-us/">Contact</a>')
        self.assertNotContains(home, 'Provider Portal')

        services = self.client.get('/customer/services/')
        self.assertEqual(services.status_code, 200)
        self.assertTemplateUsed(services, 'services.html')
        self.assertContains(services, 'href="/customer/home/">Home</a>')
        self.assertContains(services, 'href="/customer/my-bookings/">Bookings</a>')
        self.assertContains(services, 'href="/customer/services/" class="btn btn-primary site-book-button"')

    def test_page_navigation_uses_django_routes(self):
        for url in (
            '/',
            '/login/',
            '/register/',
            '/provider-login/',
            '/provider-register/',
            '/become-provider/',
            '/bookings/',
            '/services/',
            '/about-us/',
            '/contact-us/',
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, '.html')

    def test_staticfiles_include_portal_assets_but_not_templates(self):
        for path in (
            'customer/customer-portal.css',
            'customer/customer-portal.js',
            'provider/provider-dashboard.css',
            'provider/provider-portal.js',
            'provider/provider.js',
        ):
            with self.subTest(path=path):
                self.assertIsNotNone(finders.find(path))

        self.assertIsNone(finders.find('customer/dashboard.html'))
        self.assertIsNone(finders.find('provider/dashboard.html'))

    def test_bookings_page_uses_static_stylesheet_and_django_navigation(self):
        response = self.client.get('/bookings/')

        self.assertContains(response, 'href="/static/css/bookings.css"')
        self.assertContains(response, 'href="/login/" class="btn btn-warning mt-3"')
        self.assertContains(response, 'href="/services/" class="btn btn-primary"')

    def test_services_page_loads_motion_aware_service_assets(self):
        response = self.client.get('/services/')
        self.assertContains(response, '/static/css/services.css?v=2')
        self.assertContains(response, '/static/js/services.js?v=4')

    def test_home_footer_has_customer_provider_about_and_contact_links(self):
        response = self.client.get('/')
        for expected in (
            'href="/about-us/">About Us',
            'href="/contact-us/">Contact Us',
            'href="/login/">Customer Login',
            'href="/register/">Customer Register',
            'href="/provider-login/?provider=1">Provider Login',
            'href="/provider-register/?provider=1">Provider Register',
            'href="mailto:support@fixora.com"',
            'href="tel:+919876543210"',
            'aria-label="Popular home services"',
            'href="/services/?service=Electrician"',
            'href="/services/?service=AC+Repair"',
        ):
            with self.subTest(expected=expected):
                self.assertContains(response, expected)

    def test_public_page_footers_include_provider_walk_animation(self):
        for url in ('/', '/services/', '/about-us/', '/contact-us/'):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'footer-provider-walkway')
                self.assertEqual(response.content.count(b'class="footer-walker-figure"'), 3)
                self.assertEqual(response.content.count(b'class="walker-head"'), 3)

    def test_customer_pages_do_not_include_provider_walk_animation(self):
        user = get_user_model().objects.create_user(
            username='customer-portal@example.com',
            email='customer-portal@example.com',
            password='SecureTestPassword42!',
        )
        CustomerProfile.objects.create(user=user, phone='9876543210')
        self.client.force_login(user)
        session = self.client.session
        session['fixora_account_type'] = 'customer'
        session.save()
        urls = (
            '/customer/dashboard/',
            '/customer/my-bookings/',
            '/customer/payments-wallet/',
            '/customer/track-service/',
            '/customer/reviews-ratings/',
            '/customer/profile/',
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, 'footer-provider-walkway')
                self.assertNotContains(response, 'footer-walker-figure')
                self.assertNotContains(response, '/static/css/customer-portal-walk.css')

    def test_home_navbar_has_primary_links_and_booking_action(self):
        response = self.client.get('/')
        for expected in (
            'class="navbar navbar-expand-lg navbar-light bg-white fixed-top site-navbar"',
            'href="/services/">Services</a>',
            'href="/about-us/">About Us</a>',
            'href="/contact-us/">Contact</a>',
            'href="/provider-login/?provider=1"',
            'href="/services/" class="btn btn-primary site-book-button"',
            'aria-controls="siteNavbar"',
            'aria-label="Toggle navigation"',
        ):
            with self.subTest(expected=expected):
                self.assertContains(response, expected)

    def test_home_and_services_footers_have_dynamic_account_links(self):
        for url in ('/', '/services/'):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'data-site-account-links')
                self.assertContains(response, 'Customer Login')
                self.assertContains(response, 'Provider Register')
                self.assertContains(response, 'src="/static/js/nav-user.js?v=4" defer')

    def test_public_pages_share_the_site_navbar(self):
        for url in (
            '/',
            '/services/',
            '/bookings/',
            '/about-us/',
            '/contact-us/',
            '/login/',
            '/register/',
            '/provider-login/',
            '/provider-register/',
            '/become-provider/',
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'id="siteNavbar"')
                self.assertContains(response, 'aria-label="Toggle navigation"')
                self.assertContains(response, 'class="btn btn-primary site-book-button"')
                self.assertContains(response, 'src="/static/js/nav-user.js?v=4" defer')

    def test_about_and_contact_pages_render(self):
        about = self.client.get('/about-us/')
        self.assertContains(about, 'Home care should feel')
        self.assertContains(about, 'href="/contact-us/"')

        contact = self.client.get('/contact-us/')
        self.assertContains(contact, 'Send us a message')
        self.assertContains(contact, 'name="csrfmiddlewaretoken"')


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class ContactPageTests(TestCase):
    def test_valid_contact_message_is_sent_to_support(self):
        response = self.client.post('/contact-us/', {
            'name': 'Fixora Customer',
            'email': 'customer@example.com',
            'subject': 'Booking help',
            'message': 'I need help with my booking.',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Your message has been sent.')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['support@fixora.com'])
        self.assertEqual(mail.outbox[0].reply_to, ['customer@example.com'])
        self.assertIn('I need help with my booking.', mail.outbox[0].body)

    def test_invalid_contact_message_is_not_sent(self):
        response = self.client.post('/contact-us/', {
            'name': 'Fixora Customer',
            'email': 'not-an-email',
            'subject': 'Booking help',
            'message': 'I need help with my booking.',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(response, 'Enter a valid email address.')


class CustomerAndProviderPortalApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.customer = User.objects.create_user(
            username='customer@example.com',
            email='customer@example.com',
            first_name='Test Customer',
            password='SecureTestPassword42!',
        )
        CustomerProfile.objects.create(user=self.customer, phone='9876543210')
        self.provider = User.objects.create_user(
            username='provider@example.com',
            email='provider@example.com',
            first_name='Test Provider',
            password='SecureTestPassword42!',
        )
        self.provider_profile = ProviderProfile.objects.create(
            user=self.provider,
            phone='9876543211',
            service='Plumbing',
            experience='3-5 years',
            city='Pune',
            about='Experienced plumbing professional.',
            status='Approved',
        )

    def create_booking(self, client):
        client.force_login(self.customer)
        return client.post(
            '/api/bookings/',
            data=json.dumps({
                'serviceId': 1,
                'date': (timezone.localdate() + timedelta(days=1)).isoformat(),
                'time': '10:30',
                'contactNumber': '9876543210',
                'address': '12 Main Street',
                'description': 'Repair a leaking kitchen tap.',
                'paymentMethod': 'UPI',
            }),
            content_type='application/json',
        )

    def provider_login(self, client):
        response = client.post(
            '/api/auth/login/',
            data=json.dumps({
                'email': self.provider.email,
                'password': 'SecureTestPassword42!',
                'accountType': 'provider',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)

    def test_approved_provider_cannot_change_service_without_admin_review(self):
        provider_client = Client()
        self.provider_login(provider_client)
        payload = {
            'phone': '9876543211',
            'service': 'Electrician',
            'city': 'Pune',
            'experience': '3-5 years',
            'about': 'Experienced professional.',
        }

        rejected = provider_client.patch(
            '/api/provider/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(rejected.status_code, 403)
        self.provider_profile.refresh_from_db()
        self.assertEqual(self.provider_profile.service, 'Plumbing')
        self.assertEqual(self.provider_profile.status, 'Approved')

        payload['service'] = 'Plumbing'
        payload['city'] = 'Mumbai'
        updated = provider_client.patch(
            '/api/provider/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(updated.status_code, 200)
        self.provider_profile.refresh_from_db()
        self.assertEqual(self.provider_profile.city, 'Mumbai')
        self.assertEqual(self.provider_profile.status, 'Approved')

    def test_customer_provider_application_switches_to_provider_portal(self):
        self.client.force_login(self.customer)
        response = self.client.post(
            '/api/provider/apply/',
            data=json.dumps({
                'service': 'Plumbing',
                'city': 'Pune',
                'experience': '3-5 years',
                'about': 'Experienced plumbing professional.',
                'phone': '9876543210',
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            self.client.get('/api/auth/me/').json()['accountType'],
            'provider',
        )
        provider_portal = self.client.get('/api/provider/')
        self.assertEqual(provider_portal.status_code, 200)
        self.assertEqual(
            provider_portal.json()['provider']['status'],
            'Pending review',
        )

    def test_customer_profile_payments_and_review_are_persisted(self):
        self.client.force_login(self.customer)
        profile = self.client.patch(
            '/api/customer/profile/',
            data=json.dumps({
                'name': 'Updated Name',
                'phone': '9876543212',
                'alternatePhone': '9876543213',
                'address': 'New service address',
                'savedAddresses': ['Home address', 'Office address'],
                'servicePreferences': ['Plumbing', 'Deep Cleaning'],
                'notificationPreferences': {
                    'email': True,
                    'sms': False,
                    'booking_updates': True,
                    'promotions': False,
                },
            }),
            content_type='application/json',
        )
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()['user']['address'], 'New service address')
        self.assertEqual(profile.json()['user']['alternatePhone'], '9876543213')
        self.assertEqual(profile.json()['user']['savedAddresses'], ['Home address', 'Office address'])
        self.assertEqual(profile.json()['user']['servicePreferences'], ['Plumbing', 'Deep Cleaning'])
        self.assertTrue(profile.json()['user']['notificationPreferences']['email'])
        self.customer.customer_profile.refresh_from_db()
        self.assertEqual(self.customer.customer_profile.saved_addresses, ['Home address', 'Office address'])

        created = self.create_booking(self.client)
        booking = Booking.objects.get(pk=created.json()['booking']['bookingPk'])
        self.assertEqual(booking.customer.first_name, 'Updated Name')
        self.assertEqual(booking.payment_method, 'UPI')
        payment = Payment.objects.get(booking=booking)
        self.assertEqual(payment.amount, booking.amount)
        self.assertEqual(payment.payment_method, 'UPI')
        self.assertEqual(payment.status, 'Pending Online Payment')

        payments = self.client.get('/api/customer/payments/').json()
        self.assertEqual(payments['onlineCount'], 1)
        self.assertEqual(payments['payments'][0]['paymentStatus'], 'Pending Online Payment')
        self.assertEqual(payments['payments'][0]['amount'], '₹ 299')

        booking.provider = self.provider_profile
        booking.booking_status = 'Completed'
        booking.otp_verified = True
        booking.save()
        review_response = self.client.post(
            '/api/customer/reviews/',
            data=json.dumps({
                'bookingPk': booking.pk,
                'rating': 5,
                'text': 'Excellent service.',
            }),
            content_type='application/json',
        )
        self.assertEqual(review_response.status_code, 201)
        self.assertEqual(Review.objects.get().provider, self.provider_profile)
        duplicate = self.client.post(
            '/api/customer/reviews/',
            data=json.dumps({
                'bookingPk': booking.pk,
                'rating': 5,
                'text': 'A second review.',
            }),
            content_type='application/json',
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_customer_profile_rejects_invalid_additional_details(self):
        self.client.force_login(self.customer)
        invalid = self.client.patch(
            '/api/customer/profile/',
            data=json.dumps({
                'name': 'Test Customer',
                'phone': '9876543210',
                'alternatePhone': '123',
                'address': 'Home',
                'savedAddresses': [],
                'servicePreferences': ['Unknown Service'],
                'notificationPreferences': {'email': 'yes'},
            }),
            content_type='application/json',
        )
        self.assertEqual(invalid.status_code, 400)
        self.customer.customer_profile.refresh_from_db()
        self.assertEqual(self.customer.customer_profile.alternate_phone, '')
        self.assertEqual(self.customer.customer_profile.saved_addresses, [])

    def test_customer_can_change_password_with_current_password(self):
        self.client.force_login(self.customer)
        url = '/api/customer/change-password/'
        incorrect = self.client.post(
            url,
            data=json.dumps({
                'currentPassword': 'wrong-current-password',
                'newPassword': 'NewSecurePassword42!',
                'confirmPassword': 'NewSecurePassword42!',
            }),
            content_type='application/json',
        )
        self.assertEqual(incorrect.status_code, 400)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password('SecureTestPassword42!'))

        mismatch = self.client.post(
            url,
            data=json.dumps({
                'currentPassword': 'SecureTestPassword42!',
                'newPassword': 'NewSecurePassword42!',
                'confirmPassword': 'DifferentSecurePassword42!',
            }),
            content_type='application/json',
        )
        self.assertEqual(mismatch.status_code, 400)

        changed = self.client.post(
            url,
            data=json.dumps({
                'currentPassword': 'SecureTestPassword42!',
                'newPassword': 'NewSecurePassword42!',
                'confirmPassword': 'NewSecurePassword42!',
            }),
            content_type='application/json',
        )
        self.assertEqual(changed.status_code, 200)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password('NewSecurePassword42!'))
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 200)

    def test_customer_change_password_requires_customer_session(self):
        response = self.client.post(
            '/api/customer/change-password/',
            data=json.dumps({
                'currentPassword': 'SecureTestPassword42!',
                'newPassword': 'NewSecurePassword42!',
                'confirmPassword': 'NewSecurePassword42!',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 401)

    def test_provider_assignment_otp_completion_and_review_visibility(self):
        customer_client = Client()
        created = self.create_booking(customer_client)
        booking_id = created.json()['booking']['bookingPk']

        provider_client = Client()
        self.provider_login(provider_client)
        available = provider_client.get('/api/provider/').json()
        self.assertEqual(len(available['bookings']), 1)
        accepted = provider_client.post(
            f'/api/provider/bookings/{booking_id}/',
            data=json.dumps({'action': 'Accepted'}),
            content_type='application/json',
        )
        self.assertEqual(accepted.status_code, 200)

        customer_booking = customer_client.get('/api/bookings/').json()['bookings'][0]
        otp = customer_booking['verificationOtp']
        provider_booking = provider_client.get('/api/provider/').json()['bookings'][0]
        self.assertNotIn('verificationOtp', provider_booking)

        wrong_otp = provider_client.post(
            f'/api/provider/bookings/{booking_id}/',
            data=json.dumps({'action': 'Completed', 'otp': '000000'}),
            content_type='application/json',
        )
        self.assertEqual(wrong_otp.status_code, 400)
        completed = provider_client.post(
            f'/api/provider/bookings/{booking_id}/',
            data=json.dumps({'action': 'Completed', 'otp': otp}),
            content_type='application/json',
        )
        self.assertEqual(completed.status_code, 200)
        completed_booking = Booking.objects.get(pk=booking_id)
        self.assertTrue(completed_booking.otp_verified)
        self.assertEqual(completed_booking.verification_otp, '')
        self.assertTrue(check_password(otp, completed_booking.verified_otp_hash))
        self.assertIsNotNone(completed_booking.otp_verified_at)

        review = customer_client.post(
            '/api/customer/reviews/',
            data=json.dumps({
                'bookingPk': booking_id,
                'rating': 4,
                'text': 'Professional and timely.',
            }),
            content_type='application/json',
        )
        self.assertEqual(review.status_code, 201)
        provider_reviews = provider_client.get('/api/provider/').json()['reviews']
        self.assertEqual(len(provider_reviews), 1)
        self.assertEqual(provider_reviews[0]['rating'], 4)

    def test_provider_only_sees_and_can_act_on_matching_service_requests(self):
        cleaning_provider_user = get_user_model().objects.create_user(
            username='cleaner@example.com',
            email='cleaner@example.com',
            password='SecureTestPassword42!',
        )
        cleaning_provider = ProviderProfile.objects.create(
            user=cleaning_provider_user,
            phone='9876543212',
            service='Cleaning',
            city='Pune',
            status='Approved',
        )
        ac_provider_user = get_user_model().objects.create_user(
            username='ac-provider@example.com',
            email='ac-provider@example.com',
            password='SecureTestPassword42!',
        )
        ProviderProfile.objects.create(
            user=ac_provider_user,
            phone='9876543213',
            service='AC Repair',
            city='Pune',
            status='Approved',
        )
        customer_client = Client()
        plumbing_booking = self.create_booking(customer_client).json()['booking']
        ac_booking_response = customer_client.post(
            '/api/bookings/',
            data=json.dumps({
                'serviceId': 2,
                'date': (timezone.localdate() + timedelta(days=1)).isoformat(),
                'time': '11:30',
                'contactNumber': '9876543210',
                'address': '12 Main Street',
                'description': 'AC is not cooling.',
                'paymentMethod': 'Cash Payment',
            }),
            content_type='application/json',
        )
        self.assertEqual(ac_booking_response.status_code, 201)
        ac_booking = ac_booking_response.json()['booking']

        plumbing_provider_client = Client()
        self.provider_login(plumbing_provider_client)
        plumbing_requests = plumbing_provider_client.get(
            '/api/provider/',
        ).json()['bookings']
        self.assertEqual(
            [booking['bookingPk'] for booking in plumbing_requests],
            [plumbing_booking['bookingPk']],
        )

        cleaning_provider_client = Client()
        response = cleaning_provider_client.post(
            '/api/auth/login/',
            data=json.dumps({
                'email': cleaning_provider.user.email,
                'password': 'SecureTestPassword42!',
                'accountType': 'provider',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        cleaning_requests = cleaning_provider_client.get(
            '/api/provider/',
        ).json()['bookings']
        self.assertEqual(cleaning_requests, [])
        self.assertEqual(
            cleaning_provider_client.post(
                f"/api/provider/bookings/{ac_booking['bookingPk']}/",
                data=json.dumps({'action': 'Accepted'}),
                content_type='application/json',
            ).status_code,
            404,
        )

        ac_provider_client = Client()
        response = ac_provider_client.post(
            '/api/auth/login/',
            data=json.dumps({
                'email': ac_provider_user.email,
                'password': 'SecureTestPassword42!',
                'accountType': 'provider',
            }),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        ac_requests = ac_provider_client.get('/api/provider/').json()['bookings']
        self.assertEqual(
            [booking['bookingPk'] for booking in ac_requests],
            [ac_booking['bookingPk']],
        )

    def test_public_provider_directory_filters_approved_providers_by_service_and_city(self):
        another_provider = get_user_model().objects.create_user(
            username='another-provider@example.com',
            email='another-provider@example.com',
            first_name='Another Provider',
            password='SecureTestPassword42!',
        )
        ProviderProfile.objects.create(
            user=another_provider,
            phone='9876543212',
            service='Plumbing',
            city='Mumbai',
            status='Approved',
        )
        pending_provider = get_user_model().objects.create_user(
            username='pending-provider@example.com',
            email='pending-provider@example.com',
            password='SecureTestPassword42!',
        )
        ProviderProfile.objects.create(
            user=pending_provider,
            phone='9876543213',
            service='Plumbing',
            city='Pune',
            status='Pending review',
        )

        response = self.client.get(
            '/api/providers/',
            {'service': 'plumbing', 'city': 'pun'},
        )

        self.assertEqual(response.status_code, 200)
        providers = response.json()['providers']
        self.assertEqual(len(providers), 1)
        self.assertEqual(providers[0]['name'], 'Test Provider')
        self.assertEqual(providers[0]['city'], 'Pune')
        self.assertNotIn('phone', providers[0])
        self.assertNotIn('email', providers[0])

    def test_provider_directory_rejects_unknown_service(self):
        response = self.client.get('/api/providers/', {'service': 'Unknown'})
        self.assertEqual(response.status_code, 400)

    def test_admin_can_bulk_approve_and_reject_provider_applications(self):
        provider_admin = ProviderProfileAdmin(ProviderProfile, fixora_admin_site)
        queryset = ProviderProfile.objects.filter(pk=self.provider_profile.pk)

        provider_admin.approve_applications(None, queryset)
        self.provider_profile.refresh_from_db()
        self.assertEqual(self.provider_profile.status, 'Approved')

        provider_admin.reject_applications(None, queryset)
        self.provider_profile.refresh_from_db()
        self.assertEqual(self.provider_profile.status, 'Rejected')

from customers.models import Client, Domain, UserTenant
from django.contrib.auth import get_user_model
from django.db import connection
from django_tenants.test.cases import TenantTestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient


class SchemaIsolationTests(TenantTestCase):
    @classmethod
    def get_test_tenant_domain(cls):
        return "company-a.localhost"

    @classmethod
    def get_test_schema_name(cls):
        return "company_a_test"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        connection.set_schema_to_public()
        cls.company_b = Client.objects.create(
            schema_name="company_b_test", name="Company B"
        )
        cls.company_b_domain = Domain.objects.create(
            domain="company-b.localhost", tenant=cls.company_b, is_primary=True
        )
        connection.set_tenant(cls.tenant)
        # TenantTestCase itself omits Django's transactional TestCase setup.
        super(TenantTestCase, cls).setUpClass()

    @classmethod
    def tearDownClass(cls):
        connection.set_schema_to_public()
        super(TenantTestCase, cls).tearDownClass()
        cls.company_b_domain.delete()
        cls.company_b.delete(force_drop=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        connection.set_schema_to_public()
        User = get_user_model()
        cls.user_a = User.objects.create_user("alice", password="password123")
        cls.user_b = User.objects.create_user("bob", password="password123")
        UserTenant.objects.create(user=cls.user_a, tenant=cls.tenant, is_admin=True)
        UserTenant.objects.create(user=cls.user_b, tenant=cls.company_b, is_admin=True)
        cls.token_a = Token.objects.create(user=cls.user_a)
        cls.token_b = Token.objects.create(user=cls.user_b)
        connection.set_tenant(cls.tenant)

    def client_for(self, token, host):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        client.defaults["HTTP_HOST"] = host
        return client

    def test_host_selects_schema_and_membership_blocks_other_host(self):
        a = self.client_for(self.token_a, "company-a.localhost")
        b = self.client_for(self.token_b, "company-b.localhost")
        post_a = a.post(
            "/api/posts/", {"title": "A post", "content": "alpha"}, format="json"
        )
        post_b = b.post(
            "/api/posts/", {"title": "B post", "content": "beta"}, format="json"
        )
        self.assertEqual(post_a.status_code, 201)
        self.assertEqual(post_b.status_code, 201)
        self.assertEqual(
            [row["title"] for row in a.get("/api/posts/").data], ["A post"]
        )
        self.assertEqual(
            [row["title"] for row in b.get("/api/posts/").data], ["B post"]
        )
        self.assertEqual(a.get(f"/api/posts/{post_b.data['id']}/").status_code, 404)
        self.assertEqual(
            a.put(
                f"/api/posts/{post_b.data['id']}/",
                {"title": "hijack", "content": "x"},
                format="json",
            ).status_code,
            404,
        )
        self.assertEqual(
            a.patch(
                f"/api/posts/{post_b.data['id']}/", {"title": "hijack"}, format="json"
            ).status_code,
            404,
        )
        self.assertEqual(a.delete(f"/api/posts/{post_b.data['id']}/").status_code, 404)
        self.assertEqual(
            b.get(f"/api/posts/{post_b.data['id']}/").data["title"], "B post"
        )
        wrong_host = self.client_for(self.token_a, "company-b.localhost")
        self.assertEqual(wrong_host.get("/api/posts/").status_code, 403)
        self.assertEqual(
            wrong_host.put(
                f"/api/posts/{post_b.data['id']}/",
                {"title": "hijack", "content": "x"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            wrong_host.delete(f"/api/posts/{post_b.data['id']}/").status_code, 403
        )

    def test_unauthenticated_and_public_hosts_cannot_read_blog(self):
        self.assertEqual(
            APIClient().get("/api/posts/", HTTP_HOST="company-a.localhost").status_code,
            401,
        )
        public = self.client_for(self.token_a, "localhost")
        self.assertEqual(public.get("/api/posts/").status_code, 403)

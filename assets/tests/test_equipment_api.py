from django.test import TestCase
from django.urls import reverse


class EquipmentAPITest(TestCase):

    def test_api_url_exists(self):
        url = reverse("equipment-list")

        self.assertEqual(url, "/api/equipment/")
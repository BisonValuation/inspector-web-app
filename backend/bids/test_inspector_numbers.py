from django.test import TestCase
from django.contrib.auth import get_user_model
from .models import Inspector, InspectorNumberSequence
from .inspector_views import serialize_inspector

class InspectorNumberTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(username='number-admin', email='owner@example.com', is_superuser=True)

    def test_numbering_starts_at_10001_and_keeps_internal_ids_separate(self):
        first = Inspector.objects.create(owner=self.admin, name='First', email='first@example.com')
        second = Inspector.objects.create(owner=self.admin, name='Second', email='second@example.com')
        self.assertEqual(first.inspectorNumber, 10001)
        self.assertEqual(second.inspectorNumber, 10002)
        data = serialize_inspector(first)
        self.assertEqual(data['id'], first.pk)
        self.assertEqual(data['inspectorNumber'], 10001)
        first.name = 'Renamed'; first.save()
        first.refresh_from_db()
        self.assertEqual(first.inspectorNumber, 10001)

    def test_deleted_numbers_are_not_reused(self):
        first = Inspector.objects.create(owner=self.admin, name='First', email='first@example.com')
        first.delete()
        second = Inspector.objects.create(owner=self.admin, name='Next', email='next@example.com')
        self.assertEqual(second.inspectorNumber, 10002)

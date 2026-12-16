import json
from contextlib import closing
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .models import Bid, Job


class JobDocumentsTests(TestCase):
    def test_job_owner_can_reopen_pdfs_and_email_history(self):
        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            users = get_user_model()
            owner = users.objects.create_user(username='documents-owner', email='owner@example.com', is_superuser=True)
            bid = Bid.objects.create(owner=owner, businessName='Example')
            bid.agreement.save('engagement.pdf', ContentFile(b'%PDF-original'))
            job = Job.objects.create(owner=owner, source_bid=bid)
            self.client.force_login(owner)
            url = f'/api/jobs/{job.pk}/documents/'
            email = {'to': 'inspector@example.com', 'subject': 'Inspection request', 'body': 'Original draft'}

            def archive(pdf):
                return self.client.post(url, {
                    'pdf': SimpleUploadedFile('request.pdf', pdf, 'application/pdf'),
                    'email': json.dumps(email),
                })

            self.assertEqual(archive(b'not a PDF').status_code, 400)
            original = archive(b'%PDF-original request')
            self.assertEqual(original.status_code, 201, original.content)
            first = original.json()['id']
            second = archive(b'%PDF-second request').json()['id']
            email['body'] = 'Edited draft'
            update = self.client.patch(f'{url}{second}/', email, content_type='application/json')
            self.assertEqual(update.status_code, 200, update.content)
            job.status = 'Complete'
            job.save(update_fields=['status'])
            history = self.client.get(url).json()
            self.assertTrue(history['hasAgreement'])
            self.assertEqual([entry['id'] for entry in history['documents']], [second, first])
            self.assertEqual(history['documents'][0]['email'], email)
            self.assertEqual(history['documents'][1]['email']['body'], 'Original draft')
            for path, expected in [('agreement/', b'%PDF-original'), (f'{first}/', b'%PDF-original request')]:
                with closing(self.client.get(f'{url}{path}')) as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(b''.join(response.streaming_content), expected)
            self.assertEqual(archive(b'%PDF-third request').status_code, 409)
            job.owner = users.objects.create_user(username='other-owner')
            job.save(update_fields=['owner'])
            for path in ['', 'agreement/', f'{first}/']:
                self.assertEqual(self.client.get(f'{url}{path}').status_code, 404)

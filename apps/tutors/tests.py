from django.test import TestCase
from apps.accounts.models import User
from .models import Language


class DirectoryTests(TestCase):
    def setUp(self):
        for name, lat, price, setting in [('Nearby', 22.55, 600, 'coaching'), ('Far', 27, 300, 'home'), ('Unknown', None, 400, 'home')]:
            user = User.objects.create_user(email=f'{name}@example.test', full_name=name, role='tutor')
            profile = user.tutor_profile
            profile.__dict__.update(is_published=True, payment_completed=True, latitude=lat, longitude=88.4,
                                    price_per_hour=price, teaching_method=setting)
            profile.save()
            profile.languages.add(Language.objects.get(code='hi'))
            if name == 'Nearby':
                profile.languages.add(Language.objects.get(code='en'))

    def names(self, **params):
        response = self.client.get('/tutors/', params)
        return [p.user.full_name for p in response.context['page_obj']]

    def test_distance_before_pagination_and_price(self):
        self.assertEqual(self.names(sort_by='distance', lat='22.56', lng='88.4'), ['Nearby', 'Far', 'Unknown'])
        self.assertEqual(self.names(sort_by='price'), ['Far', 'Unknown', 'Nearby'])
        self.assertEqual(self.names(sort_by='-price'), ['Nearby', 'Unknown', 'Far'])

    def test_teaching_setting_and_bilingual_filter(self):
        self.assertEqual(self.names(teaching_method='coaching', language='both'), ['Nearby'])
        self.assertEqual(self.names(search='coaching teacher'), ['Nearby'])
        self.assertEqual(self.names(search='home tutor', language='both'), [])

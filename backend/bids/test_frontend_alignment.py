import json
from datetime import datetime, timezone as datetime_timezone
from unittest.mock import patch
from decimal import Decimal
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import Bid, BidSettings
from .calculation import default_rules, TYPES
from .tier_rates import default_tier_tables

class FrontendAlignmentTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='alignment', email='owner@example.com', is_superuser=True)
        self.client.force_login(self.user)
        self.values = dict(bidAmount='306', name='Contact', businessName='Example', totalInspectedItems=10, totalNonInspectedItems=2, inspectionRate='10', appraisalRate='20', nonAppraisalRate='3')

    def create(self, **changes):
        response = self.client.post('/api/bids/', data=json.dumps({**self.values, **changes}), content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def test_intended_use_options_persist(self):
        def save(**changes):
            return self.client.put('/api/bid-settings/', data=json.dumps({'rules': default_rules(), **changes}), content_type='application/json')

        defaults = ['Business Planning', 'Commercial Lending']
        self.assertEqual(self.client.get('/api/bid-settings/').json()['intendedUses'], defaults)
        options = [*defaults, 'Estate Planning']
        response = save(intendedUses=[*defaults, ' Estate Planning '])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(save().json()['intendedUses'], options)
        self.assertEqual(save(intendedUses=[*options, 'estate planning']).status_code, 400)
        self.assertEqual(self.client.get('/api/bid-settings/').json()['intendedUses'], options)
        self.assertEqual(save(intendedUses=[]).status_code, 200)
        self.assertEqual(self.client.get('/api/bid-settings/').json()['intendedUses'], [])

    def test_server_selects_pricing_ignoring_client_override(self):
        cases = [(TYPES[2], 'Onsite', 'tiers-v2', '146.00'), (TYPES[2], 'Desktop', 'desktop-tiers-v1', '108.00'), (TYPES[0], '', 'flat-v1', '306.00'), (TYPES[1], '', 'flat-v1', '306.00')]
        for kind, report, version, total in cases:
            with self.subTest(kind=kind, report=report):
                bid = self.create(appraisalType=kind, reportFormat=report, tier=5, calculationVersion='legacy', calculationRules={}, tierRates={})
                self.assertEqual(bid['calculationVersion'], version)
                self.assertEqual(Decimal(bid['totalBid']), Decimal(total))
                self.assertEqual(bid['tierRates'], default_tier_tables() if version in ['tiers-v2', 'desktop-tiers-v1'] else None)

    def test_defaults_and_explicit_values_survive_edits(self):
        bid = self.create(appraisalType=TYPES[0])
        self.assertEqual(bid['completionDays'], 5)
        self.assertIsNone(bid['valueDate'])
        self.assertEqual(bid['date'], timezone.localdate().isoformat())
        bid = self.create(appraisalType=TYPES[0], completionDays=8, valueDate='2026-01-02')
        result = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'businessName': 'Updated'}), content_type='application/json')
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(result.json()['completionDays'], 8)
        self.assertEqual(result.json()['valueDate'], '2026-01-02')

    def test_invalid_days_dates_and_required_fields(self):
        for change in [dict(completionDays='1.5'), dict(completionDays=-1), dict(valueDate='bad'), dict(businessName='')]:
            response = self.client.post('/api/bids/', data=json.dumps({**self.values, 'appraisalType': TYPES[0], **change}), content_type='application/json')
            self.assertEqual(response.status_code, 400, response.content)
            self.assertIn('fields', response.json())

    def test_settings_snapshots_and_no_completion_fee(self):
        original = self.create(appraisalType=TYPES[2], reportFormat='Onsite')
        rules = default_rules()
        rules[TYPES[0]].append(dict(field='completionDays', operation='add', multiplier='5.00', when='always'))
        tables = default_tier_tables()
        tables['appraisal'][0][0] = '99.00'
        BidSettings.objects.update_or_create(owner=self.user, defaults={'rules': rules, 'tierRates': tables})
        manual = self.create(appraisalType=TYPES[0])
        self.assertFalse(any(t['field'] == 'completionDays' for t in manual['calculationRules'][TYPES[0]]))
        new = self.create(appraisalType=TYPES[2], reportFormat='Onsite')
        self.assertEqual(Decimal(new['totalBid']), Decimal('1006.00'))
        old = self.client.get(f"/api/bids/{original['id']}/").json()
        self.assertEqual(old['totalBid'], original['totalBid'])
        self.assertEqual(old['tierRates'], original['tierRates'])
        result = self.client.put('/api/bid-settings/', data=json.dumps({'rules': rules}), content_type='application/json')
        self.assertEqual(result.status_code, 400)

    def test_saved_legacy_values_are_not_changed(self):
        bid = Bid.objects.create(owner=self.user, name='Old', businessName='Old', appraisalType=TYPES[0], bidAmount=1000)
        result = self.client.patch(f'/api/bids/{bid.pk}/', data=json.dumps({'businessName': 'Updated'}), content_type='application/json')
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(result.json()['calculationVersion'], 'legacy')
        self.assertIsNone(result.json()['completionDays'])
        self.assertIsNone(result.json()['valueDate'])
        self.assertEqual(result.json()['totalBid'], '1000.00')


    def test_switching_report_type_changes_pricing_mode(self):
        bid = self.create(appraisalType=TYPES[2], reportFormat='Onsite', tier=5)
        response = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'reportFormat': 'Desktop', 'appraisalRate': '20'}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['calculationVersion'], 'desktop-tiers-v1')
        self.assertEqual(response.json()['totalBid'], '108.00')
        self.assertEqual(response.json()['tierRates'], default_tier_tables())
        response = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'reportFormat': 'Onsite', 'tier': 5, 'nonAppraisalRate': '3'}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['calculationVersion'], 'tiers-v2')
        self.assertEqual(response.json()['totalBid'], '146.00')

    def test_conditional_fees_match_frontend_for_both_pricing_modes(self):
        for report, expected in [('Onsite', '191.00'), ('Desktop', '185.00')]:
            bid = self.create(appraisalType=TYPES[2], reportFormat=report, rush=True, rushFee='100', pdfOnly=True, discount='75', consolidationFee=True)
            self.assertEqual(bid['totalBid'], expected)

    def test_settings_round_trip_matches_removed_operation_controls(self):
        rules = default_rules()
        for terms in rules.values():
            for term in terms:
                term['when'] = 'rush'
                if term['field'] == 'discount':
                    term['operation'] = 'add'
        response = self.client.put('/api/bid-settings/', data=json.dumps({'rules': rules, 'tierRates': default_tier_tables()}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        for terms in response.json()['rules'].values():
            self.assertTrue(all(t['when'] == 'always' for t in terms))
            self.assertEqual(next(t for t in terms if t['field'] == 'discount')['operation'], 'subtract')
        self.assertEqual(self.client.get('/api/bid-settings/').json(), response.json())


    def test_contact_name_is_optional_as_in_admin_form(self):
        bid = self.create(appraisalType=TYPES[0], name='')
        self.assertEqual(bid['name'], '')


    def test_desktop_uses_settings_appraisal_tier_for_both_quantity_groups(self):
        tables = default_tier_tables()
        tables['appraisal'][1][1] = '12.25'
        tables['appraisal'][1][2] = '7.50'
        settings = BidSettings.objects.create(owner=self.user, tierRates=tables)
        bid = self.create(appraisalType=TYPES[2], reportFormat='Desktop', tier=2, totalInspectedItems=11, totalNonInspectedItems=21, appraisalRate='999', nonAppraisalRate='999')
        self.assertEqual(bid['appraisalRate'], '12.25')
        self.assertEqual(bid['nonAppraisalRate'], '7.50')
        self.assertEqual(bid['totalAppraisal'], '292.25')
        self.assertEqual(bid['totalBid'], '292.25')
        self.assertEqual(Decimal(bid['total']), Decimal('0.00'))
        tables['appraisal'][1][1] = '99.00'
        settings.tierRates = tables; settings.save()
        response = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'totalInspectedItems': 12}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['appraisalRate'], '12.25')
        self.assertEqual(response.json()['totalBid'], '304.50')


    def test_screenshot_tables_map_to_the_correct_saved_bid_fields(self):
        for tier in range(1, 6):
            onsite = self.create(appraisalType=TYPES[2], reportFormat='Onsite', tier=tier, totalInspectedItems=11, totalNonInspectedItems=21, nonAppraisalRate='7')
            self.assertEqual(Decimal(onsite['inspectionRate']), Decimal(tier * 10 + 1))
            self.assertEqual(Decimal(onsite['nonAppraisedInspectionRate']), Decimal(tier + 2))
            self.assertEqual(Decimal(onsite['appraisalRate']), Decimal(tier + 5))
            self.assertEqual(Decimal(onsite['total']), Decimal((tier + 2) * 11))
            desktop = self.create(appraisalType=TYPES[2], reportFormat='Desktop', tier=tier, totalInspectedItems=11, totalNonInspectedItems=21)
            self.assertEqual(Decimal(desktop['appraisalRate']), Decimal(tier + 5))
            self.assertEqual(Decimal(desktop['nonAppraisalRate']), Decimal(tier + 6))
            self.assertEqual(Decimal(desktop['totalAppraisal']), Decimal((tier + 5) * 11 + (tier + 6) * 21))
            self.assertEqual(Decimal(desktop['total']), Decimal('0'))


    def test_onsite_inspection_and_appraisal_tiers_are_independent(self):
        bid = self.create(appraisalType=TYPES[2], reportFormat='Onsite', totalInspectedItems=11, totalNonInspectedItems=21, inspectionTier=2, appraisalTier=4, nonAppraisalRate='3')
        self.assertEqual(bid['inspectionTier'], 2)
        self.assertEqual(bid['appraisalTier'], 4)
        self.assertEqual(bid['inspectionRate'], '21.00')
        self.assertEqual(bid['nonAppraisedInspectionRate'], '4.00')
        self.assertEqual(bid['appraisalRate'], '9.00')
        self.assertEqual(bid['total'], '44.00')
        self.assertEqual(bid['totalAppraisal'], '162.00')
        response = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'inspectionTier': 5}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        changed = response.json()
        self.assertEqual(changed['total'], '77.00')
        self.assertEqual(changed['totalAppraisal'], '162.00')
        self.assertEqual(changed['appraisalTier'], 4)
        response = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'appraisalTier': 1}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        changed = response.json()
        self.assertEqual(changed['total'], '77.00')
        self.assertEqual(changed['totalAppraisal'], '129.00')
        self.assertEqual(changed['inspectionTier'], 5)

    def test_onsite_inspection_falls_back_to_regular_rate_when_flat_rate_is_zero(self):
        tables = default_tier_tables()
        tables['nonAppraisedInspection'][0][0] = '0.00'
        BidSettings.objects.create(owner=self.user, tierRates=tables)
        bid = self.create(appraisalType=TYPES[2], reportFormat='Onsite')
        self.assertEqual(bid['total'], '100.00')
        self.assertEqual(bid['totalAppraisal'], '56.00')
        self.assertEqual(bid['totalBid'], '156.00')

    def test_editing_an_existing_onsite_bid_preserves_its_pricing_version(self):
        bid = self.create(appraisalType=TYPES[2], reportFormat='Onsite', tier=5)
        Bid.objects.filter(pk=bid['id']).update(calculationVersion='tiers-v1')
        response = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'businessName': 'Updated'}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['calculationVersion'], 'tiers-v1')
        self.assertEqual(response.json()['total'], '510.00')
        self.assertEqual(response.json()['totalBid'], '606.00')
        for field in ['inspectionTier', 'appraisalTier']:
            for invalid in [0, 6, '1.5']:
                result = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({field: invalid}), content_type='application/json')
                self.assertEqual(result.status_code, 400)


    def test_desktop_olv_and_flv_change_price_using_saved_percentages(self):
        for selected, expected in [({}, '50.00'), ({'orderlyLiquidationValue': True}, '52.50'), ({'forcedLiquidationValue': True}, '51.00'), ({'orderlyLiquidationValue': True, 'forcedLiquidationValue': True}, '53.50')]:
            bid = self.create(appraisalType=TYPES[2], reportFormat='Desktop', totalInspectedItems=10, totalNonInspectedItems=0, **selected)
            self.assertEqual(bid['totalBid'], expected)
        rules = default_rules()
        for term in rules[TYPES[2]]:
            if term['field'] == 'orderlyLiquidationValue': term['multiplier'] = '7.25'
            if term['field'] == 'forcedLiquidationValue': term['multiplier'] = '3.50'
        BidSettings.objects.update_or_create(owner=self.user, defaults={'rules': rules})
        bid = self.create(appraisalType=TYPES[2], reportFormat='Desktop', totalInspectedItems=1, totalNonInspectedItems=0, orderlyLiquidationValue=True, forcedLiquidationValue=True)
        self.assertEqual(bid['totalBid'], '5.54')
        response = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'orderlyLiquidationValue': False}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['totalBid'], '5.18')


    def test_cv_bv_use_only_appraisal_fee_and_pricing_adjustments(self):
        for kind in TYPES[:2]:
            bid = self.create(appraisalType=kind, bidAmount='1000', rush=True, rushFee='100', pdfOnly=True, discount='25', additionalCharges='12.50', orderlyLiquidationValue=True, forcedLiquidationValue=True, totalInspectedItems=50, totalNonInspectedItems=40, inspectionRate='999', appraisalRate='999')
            self.assertEqual(bid['calculationVersion'], 'flat-v1')
            self.assertEqual(bid['totalBid'], '1087.50')
            self.assertEqual(Decimal(bid['total']), Decimal('0'))


    def test_cv_bv_default_rates_round_trip_and_feed_new_bids(self):
        response = self.client.put('/api/bid-settings/', data=json.dumps({'rules': default_rules(), 'valuationRates': {'cvRate': '425.50', 'bvRate': '850.00'}}), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['valuationRates'], {'cvRate': '425.50', 'bvRate': '850.00'})
        self.assertEqual(self.client.get('/api/bid-settings/').json()['valuationRates'], response.json()['valuationRates'])
        for kind, expected in [(TYPES[0], '850.00'), (TYPES[1], '425.50')]:
            bid = self.create(appraisalType=kind, bidAmount='')
            self.assertEqual(bid['bidAmount'], expected)
            self.assertEqual(bid['totalBid'], expected)
            custom = self.create(appraisalType=kind, bidAmount='900.00')
            self.assertEqual(custom['bidAmount'], '900.00')
            self.assertEqual(custom['totalBid'], '900.00')
        response = self.client.put('/api/bid-settings/', data=json.dumps({'rules': default_rules(), 'valuationRates': {'cvRate': '-1', 'bvRate': '850'}}), content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_bid_reference_resets_at_new_year_and_is_not_reused_after_deletion(self):
        with patch('bids.models.now', return_value=datetime(2027, 1, 1, 4, 59, tzinfo=datetime_timezone.utc)):
            first = self.create(appraisalType=TYPES[0])
            self.assertEqual(first['referenceNumber'], '2602001')
            Bid.objects.filter(pk=first['id']).delete()
            self.assertEqual(self.create(appraisalType=TYPES[0])['referenceNumber'], '2602002')

        with patch('bids.models.now', return_value=datetime(2027, 1, 1, 5, 0, tzinfo=datetime_timezone.utc)):
            bid = self.create(appraisalType=TYPES[0])
            self.assertEqual(bid['referenceNumber'], '2702001')
            updated = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'date': '2026-12-31'}), content_type='application/json')
            self.assertEqual(updated.status_code, 200, updated.content)
            self.assertEqual(updated.json()['referenceNumber'], '2702001')
            self.assertEqual(self.create(appraisalType=TYPES[0])['referenceNumber'], '2702002')

    def test_existing_bid_retains_legacy_reference(self):
        bid = self.create(appraisalType=TYPES[0])
        Bid.objects.filter(pk=bid['id']).update(referenceCode=None)
        updated = self.client.patch(f"/api/bids/{bid['id']}/", data=json.dumps({'businessName': 'Updated'}), content_type='application/json')
        self.assertEqual(updated.status_code, 200, updated.content)
        self.assertEqual(updated.json()['referenceNumber'], f"BID-{bid['id']:06d}")

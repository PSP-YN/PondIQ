import asyncio
import tempfile
import unittest
from pathlib import Path
import httpx
from backend.asgi import create_asgi_app
from backend.server import PondIQApp

class TestSelfServiceSignup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pond = PondIQApp(Path(self.tmp.name) / 'signup.db')
        self.app = create_asgi_app(self.pond)
    def tearDown(self):
        self.pond.close()
        self.tmp.cleanup()
    def request(self, method, path, payload=None, headers=None):
        async def run():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url='http://testserver') as client:
                return await client.request(method, path, json=payload, headers=headers)
        return asyncio.run(run())
    def payload(self, **changes):
        data = {'username':'pond-owner-1','display_name':'Test Pond Owner','password':'a-strong-password-123','farm_name':'Kaveri Fish Farm','location':'Srirangapatna','district':'Mandya','hatchery_type':'Freshwater'}
        data.update(changes)
        return data
    def test_registers_account_farm_and_allows_signin(self):
        response = self.request('POST','/api/auth/register',self.payload())
        self.assertEqual(response.status_code,201,response.text)
        data = response.json()
        self.assertEqual(data['user']['role'],'farm_admin')
        row = self.pond.conn.execute('SELECT password_hash FROM users WHERE username=?',('pond-owner-1',)).fetchone()
        self.assertTrue(row['password_hash'].startswith('pbkdf2_sha256$'))
        login = self.request('POST','/api/auth/login',{'username':'pond-owner-1','password':'a-strong-password-123'})
        self.assertEqual(login.status_code,200,login.text)
        token = login.json()['token']
        identity = self.request('GET','/api/auth/me',headers={'Authorization':'Bearer '+token})
        self.assertEqual(identity.status_code,200,identity.text)
        self.assertEqual(identity.json()['user']['farm_ids'],[data['farm']['id']])
        users = self.request('GET','/api/users',headers={'Authorization':'Bearer '+token,'X-Farm-ID':data['farm']['id']})
        self.assertEqual(users.status_code,200,users.text)
    def test_new_farm_admin_can_create_first_pond_and_data_stays_tenant_scoped(self):
        registered = self.request('POST', '/api/auth/register', self.payload())
        self.assertEqual(registered.status_code, 201, registered.text)
        farm_id = registered.json()['farm']['id']
        login = self.request('POST', '/api/auth/login', {
            'username': 'pond-owner-1', 'password': 'a-strong-password-123'
        })
        self.assertEqual(login.status_code, 200, login.text)
        token = login.json()['token']
        headers = {'Authorization': 'Bearer ' + token, 'X-Farm-ID': farm_id}
        pond_payload = {
            'code': 'P-01', 'name': 'Nursery Pond 1', 'species': 'Rohu',
            'seed_batch_code': 'MY-ROHU-01', 'stocking_count': 2500,
            'biomass_kg': 120, 'volume_m3': 180, 'aerator_kw': 1.5,
        }
        created = self.request('POST', '/api/ponds', pond_payload, headers)
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()['pond']['farm_id'], farm_id)
        self.assertEqual(created.json()['pond']['code'], 'P-01')
        duplicate = self.request('POST', '/api/ponds', pond_payload, headers)
        self.assertEqual(duplicate.status_code, 409, duplicate.text)
        invalid = self.request('POST', '/api/ponds', {**pond_payload, 'volume_m3': 0}, headers)
        self.assertEqual(invalid.status_code, 400, invalid.text)
        overview = self.request('GET', '/api/overview', headers=headers)
        self.assertEqual(overview.status_code, 200, overview.text)
        self.assertEqual([pond['id'] for pond in overview.json()['ponds']], [created.json()['pond']['id']])

        second = self.request('POST', '/api/auth/register', self.payload(
            username='another-owner', farm_name='Second Independent Farm'
        ))
        self.assertEqual(second.status_code, 201, second.text)
        second_login = self.request('POST', '/api/auth/login', {
            'username': 'another-owner', 'password': 'a-strong-password-123'
        })
        second_headers = {
            'Authorization': 'Bearer ' + second_login.json()['token'],
            'X-Farm-ID': second.json()['farm']['id'],
        }
        second_overview = self.request('GET', '/api/overview', headers=second_headers)
        self.assertEqual(second_overview.status_code, 200, second_overview.text)
        self.assertEqual(second_overview.json()['ponds'], [])

    def test_duplicate_username_does_not_create_second_farm(self):
        self.assertEqual(self.request('POST','/api/auth/register',self.payload()).status_code,201)
        count = self.pond.conn.execute('SELECT COUNT(*) FROM farms').fetchone()[0]
        duplicate = self.request('POST','/api/auth/register',self.payload(farm_name='Another Farm'))
        self.assertEqual(duplicate.status_code,409)
        self.assertEqual(self.pond.conn.execute('SELECT COUNT(*) FROM farms').fetchone()[0],count)
    def test_rejects_weak_password_and_missing_farm_location(self):
        self.assertEqual(self.request('POST','/api/auth/register',self.payload(password='short')).status_code,400)
        self.assertEqual(self.request('POST','/api/auth/register',self.payload(district='')).status_code,400)
        self.assertIsNone(self.pond.conn.execute('SELECT 1 FROM users WHERE username=?',('pond-owner-1',)).fetchone())
    def test_honeypot_does_not_create_account(self):
        response = self.request('POST','/api/auth/register',self.payload(website='filled'))
        self.assertEqual(response.status_code,202)
        self.assertIsNone(self.pond.conn.execute('SELECT 1 FROM users WHERE username=?',('pond-owner-1',)).fetchone())

if __name__ == '__main__':
    unittest.main()

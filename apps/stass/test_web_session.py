import unittest
from unittest.mock import patch
from web_session import WebSessions


class WebSessionTests(unittest.TestCase):
    origin = 'http://192.0.2.5:8080'
    def test_one_time_expiry_and_revocation(self):
        sessions=WebSessions()
        with patch('web_session.time.monotonic',return_value=10):
            code=sessions.issue(self.origin)['code']
            token=sessions.exchange(code,'local',self.origin)
            self.assertTrue(sessions.valid(token,self.origin))
            with self.assertRaises(ValueError): sessions.exchange(code,'local',self.origin)
            sessions.revoke(token)
            self.assertFalse(sessions.valid(token,self.origin))
            expiring=sessions.issue(self.origin)['code']
        with patch('web_session.time.monotonic',return_value=311):
            with self.assertRaises(ValueError): sessions.exchange(expiring,'other',self.origin)

    def test_failed_pairing_is_rate_limited(self):
        sessions=WebSessions()
        for _ in range(10):
            with self.assertRaises(ValueError):sessions.exchange('wrong','local',self.origin)
        with self.assertRaisesRegex(ValueError,'Too many'):
            sessions.exchange(sessions.issue(self.origin)['code'],'local',self.origin)


    def test_origin_activation_and_expiry_management(self):
        sessions = WebSessions()
        other = 'https://studio.example.test'
        with patch('web_session.time.monotonic', return_value=100):
            record = sessions.issue(self.origin, 60)
            ident, secret = record['id'], record['code']
            self.assertNotIn('code', sessions.list_codes()[0])
            sessions.update(ident, False)
            with self.assertRaises(ValueError):
                sessions.exchange(secret, 'peer', self.origin)
            self.assertFalse(sessions.list_codes()[0]['active'])
        with patch('web_session.time.monotonic', return_value=150):
            sessions.update(ident, True, 120)
        with patch('web_session.time.monotonic', return_value=161):
            with self.assertRaises(ValueError):
                sessions.exchange(secret, 'peer', other)
            token = sessions.exchange(secret, 'peer', self.origin)
            self.assertTrue(sessions.valid(token, self.origin))
            self.assertFalse(sessions.valid(token, other))
            with self.assertRaises(ValueError):
                sessions.update(ident, True)

    def test_named_codes_with_hour_day_and_month_expiry(self):
        for unit, seconds in [('hour', 3600), ('day', 86400), ('month', 30 * 86400)]:
            with self.subTest(unit=unit):
                sessions = WebSessions()
                duration = {'amount': 2, 'unit': unit}
                with patch('web_session.time.monotonic', return_value=100):
                    record = sessions.issue(self.origin, username=' 小与 ', duration=duration)
                    self.assertEqual(record['expiresIn'], 2 * seconds)
                    self.assertEqual(sessions.list_codes()[0]['username'], '小与')
                with patch('web_session.time.monotonic', return_value=101):
                    self.assertEqual(sessions.update(record['id'], True, duration=duration)['expiresIn'], 2 * seconds)
                with patch('web_session.time.monotonic', return_value=101 + 2 * seconds):
                    self.assertEqual(sessions.list_codes(), [])
                    with self.assertRaises(ValueError):
                        sessions.exchange(record['code'], 'peer', self.origin)

    def test_named_code_input_validation(self):
        sessions = WebSessions()
        for username, amount, unit in [
            ('  ', 1, 'hour'), ('x' * 65, 1, 'hour'), ('A', True, 'hour'),
            ('A', 1.5, 'hour'), ('A', 0, 'day'), ('A', 13, 'month'), ('A', 1, 'week'),
        ]:
            with self.subTest(username=username, amount=amount, unit=unit), self.assertRaises(ValueError):
                sessions.issue(self.origin, username=username, duration={'amount': amount, 'unit': unit})
        self.assertEqual(sessions.list_codes(), [])


if __name__=='__main__':unittest.main()

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from web_session import LEGACY_SESSION_SECONDS, WebSessions


class WebSessionTests(unittest.TestCase):
    origin = 'http://192.0.2.5:8080'

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / 'web-pairing.sqlite3'

    def test_one_time_expiry_and_revocation(self):
        sessions=WebSessions(self.db)
        with patch('web_session.time.monotonic',return_value=10):
            code=sessions.issue(self.origin)['code']
            token, max_age = sessions.exchange(code, 'local', self.origin)
            self.assertEqual(max_age, LEGACY_SESSION_SECONDS)
            self.assertTrue(sessions.valid(token,self.origin))
            with self.assertRaises(ValueError): sessions.exchange(code,'local',self.origin)
            sessions.revoke(token)
            self.assertFalse(sessions.valid(token,self.origin))
            expiring=sessions.issue(self.origin)['code']
        with patch('web_session.time.monotonic',return_value=311):
            with self.assertRaises(ValueError): sessions.exchange(expiring,'other',self.origin)

    def test_failed_pairing_is_rate_limited(self):
        sessions=WebSessions(self.db)
        for _ in range(10):
            with self.assertRaises(ValueError):sessions.exchange('wrong','local',self.origin)
        with self.assertRaisesRegex(ValueError, '配对次数过多'):
            sessions.exchange(sessions.issue(self.origin)['code'],'local',self.origin)


    def test_origin_activation_and_expiry_management(self):
        sessions = WebSessions(self.db)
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
            token, _ = sessions.exchange(secret, 'peer', self.origin)
            self.assertTrue(sessions.valid(token, self.origin))
            self.assertFalse(sessions.valid(token, other))
            with self.assertRaises(ValueError):
                sessions.update(ident, True)

    def test_named_codes_with_hour_day_and_month_expiry(self):
        for unit, seconds in [('hour', 3600), ('day', 86400), ('month', 30 * 86400)]:
            with self.subTest(unit=unit), patch('web_session.time.time', return_value=100) as wall:
                sessions = WebSessions(self.db.with_name(unit + '.sqlite3'))
                duration = {'amount': 2, 'unit': unit}
                record = sessions.issue(self.origin, username=' 小与 ', duration=duration)
                self.assertEqual(record['expiresIn'], 2 * seconds)
                self.assertEqual(record['expiresAt'], 100 + 2 * seconds)
                self.assertEqual(sessions.list_codes()[0]['username'], '小与')
                self.assertNotIn('code', sessions.list_codes()[0])
                wall.return_value = 101
                updated = sessions.update(record['id'], True, duration=duration)
                self.assertEqual(updated['expiresIn'], 2 * seconds - 1)
                wall.return_value = 100 + 2 * seconds - 1
                token, max_age = sessions.exchange(record['code'], 'peer', self.origin)
                self.assertEqual(max_age, 1)
                self.assertTrue(sessions.valid(token, self.origin))
                wall.return_value += 1
                self.assertFalse(sessions.valid(token, self.origin))
                self.assertEqual(sessions.list_codes(), [])
                with self.assertRaises(ValueError):
                    sessions.exchange(record['code'], 'peer', self.origin)

    def test_twelve_months_reusable_across_browsers_restart_and_reactivation(self):
        duration = {'amount': 12, 'unit': 'month'}
        full_term = 360 * 86400
        with patch('web_session.time.time', return_value=100) as wall:
            sessions = WebSessions(self.db)
            record = sessions.issue(self.origin, username='Local team', duration=duration)
            first, first_age = sessions.exchange(record['code'], 'peer1', self.origin)
            self.assertEqual(first_age, full_term)
            wall.return_value += 13 * 3600
            restarted = WebSessions(self.db)
            with self.assertRaises(ValueError):
                restarted.exchange(record['code'], 'peer2', self.origin.replace(':8080', ':8081'))
            second, second_age = restarted.exchange(record['code'], 'peer2', self.origin)
            self.assertNotEqual(first, second)
            self.assertEqual(second_age, full_term - 13 * 3600)
            self.assertTrue(restarted.valid(first, self.origin))
            self.assertTrue(restarted.valid(second, self.origin))
            self.assertFalse(restarted.valid(second, self.origin.replace(':8080', ':8081')))
            stored = self.db.read_bytes()
            for secret in (record['code'], first, second):
                self.assertNotIn(secret.encode(), stored)
            self.assertEqual(restarted.list_codes()[0]['id'], record['id'])
            restarted.update(record['id'], False)
            self.assertFalse(sessions.valid(first, self.origin))
            self.assertFalse(restarted.valid(second, self.origin))
            with self.assertRaises(ValueError):
                restarted.exchange(record['code'], 'peer2', self.origin)
            restarted.update(record['id'], True)
            third, third_age = restarted.exchange(record['code'], 'peer2', self.origin)
            self.assertFalse(restarted.valid(first, self.origin))
            self.assertTrue(restarted.valid(third, self.origin))
            self.assertEqual(third_age, second_age)

    def test_shortening_applies_to_existing_session(self):
        with patch('web_session.time.time', return_value=100) as wall:
            sessions = WebSessions(self.db)
            record = sessions.issue(self.origin, username='A', duration={'amount': 12, 'unit': 'month'})
            token, _ = sessions.exchange(record['code'], 'peer', self.origin)
            wall.return_value += 120
            sessions.update(record['id'], True, duration={'amount': 1, 'unit': 'hour'})
            self.assertTrue(sessions.valid(token, self.origin))
            wall.return_value = 100 + 3600
            self.assertFalse(sessions.valid(token, self.origin))
            with self.assertRaises(ValueError):
                sessions.update(record['id'], True, duration={'amount': 1, 'unit': 'day'})

    def test_named_https_remains_one_time_with_legacy_session(self):
        origin = 'https://studio.example.test'
        sessions = WebSessions(self.db)
        record = sessions.issue(origin, username='A', duration={'amount': 1, 'unit': 'month'})
        self.assertFalse(record['reusable'])
        token, max_age = sessions.exchange(record['code'], 'peer', origin)
        self.assertEqual(max_age, LEGACY_SESSION_SECONDS)
        self.assertTrue(sessions.valid(token, origin))
        self.assertFalse(WebSessions(self.db).valid(token, origin))
        with self.assertRaises(ValueError):
            sessions.exchange(record['code'], 'peer', origin)

    def test_launcher_ticket_stages_revocation_expiry_and_session_reuse(self):
        sessions = WebSessions(self.db)
        bridge = 'http://127.0.0.1:50201'
        with patch('web_session.time.time', return_value=100) as wall:
            grant = sessions.issue(self.origin, username='LAN', duration={'amount': 12, 'unit': 'month'})
            def issue():
                return sessions.issue_ticket(grant['code'], 'peer', self.origin, bridge)
            def arrive(ticket):
                return sessions.use_ticket(ticket, bridge, self.origin)
            def finish(ticket, cookie=''):
                return sessions.use_ticket(ticket, self.origin, self.origin, browser_token=cookie)

            ticket = issue()
            with self.assertRaises(ValueError):
                finish(ticket)
            with self.assertRaises(ValueError):
                sessions.use_ticket(ticket, 'http://127.0.0.1:50202', self.origin)
            with self.assertRaises(ValueError):
                sessions.use_ticket(ticket, bridge, self.origin + '1')
            confirmation = arrive(ticket)
            with self.assertRaises(ValueError):
                arrive(ticket)
            cookie, age = finish(confirmation)
            self.assertEqual(age, 360 * 86400)
            with self.assertRaises(ValueError):
                finish(confirmation)
            wall.return_value += 5 * 86400
            self.assertTrue(sessions.valid(cookie, self.origin))
            self.assertEqual(finish(arrive(issue()), cookie), (cookie, 355 * 86400))
            ticket = issue()
            wall.return_value += 60
            with self.assertRaises(ValueError):
                arrive(ticket)
            confirm = arrive(issue())
            sessions.update(grant['id'], False)
            with self.assertRaisesRegex(ValueError, '停用'):
                issue()
            sessions.update(grant['id'], True)
            with self.assertRaises(ValueError):
                finish(confirm)
            wall.return_value = grant['expiresAt']
            with self.assertRaisesRegex(ValueError, '到期'):
                issue()

    def test_named_code_input_validation(self):
        sessions = WebSessions(self.db)
        for username, amount, unit in [
            ('  ', 1, 'hour'), ('x' * 65, 1, 'hour'), ('A', True, 'hour'),
            ('A', 1.5, 'hour'), ('A', 0, 'day'), ('A', 13, 'month'), ('A', 1, 'week'),
        ]:
            with self.subTest(username=username, amount=amount, unit=unit), self.assertRaises(ValueError):
                sessions.issue(self.origin, username=username, duration={'amount': amount, 'unit': unit})
        self.assertEqual(sessions.list_codes(), [])


if __name__ == '__main__':
    unittest.main()

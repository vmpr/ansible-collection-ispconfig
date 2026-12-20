# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import io
import json
import re

import pytest

from ansible_collections.vmpr.ispconfig.plugins.module_utils import ispconfig
from ansible_collections.vmpr.ispconfig.plugins.modules import dns_record, dns_zone

ZONE = dict(name='app.example.com', ns='ns1.example.com', mbox='hostmaster.example.com')
APEX = dict(zone='app.example.com', name='app.example.com')


class Exit(Exception):
    pass


class Fail(Exception):
    pass


class FakeAPI:
    """Stands in for remote/json.php and keeps zones and records the way the ISPConfig database returns them."""

    def __init__(self):
        self.zones, self.records, self.owners, self.calls, self.last_id = {}, {}, {}, [], 0

    def open_url(self, url, data=None, **kwargs):
        method, body = url.split('?')[1], json.loads(data)
        self.calls.append(method)
        try:
            if method != 'login' and body.pop('session_id') != 'session-1':
                raise LookupError('No valid session.')
            rr = re.match(r'dns_(a|ns)_(add|update|delete)$', method)
            response = self.rr(rr.group(1).upper(), rr.group(2), **body) if rr else getattr(self, method)(**body)
            answer = dict(code='ok', message='', response=response)
        except LookupError as exc:
            answer = dict(code='remote_fault', message=str(exc), response=False)
        return io.BytesIO(json.dumps(answer).encode('utf-8'))

    @staticmethod
    def row(params, **more):
        return dict(((key, str(value)) for key, value in params.items()), **more)

    def login(self, username, password):
        if password != 'secret':
            raise LookupError('The login failed. Username or password wrong.')
        return 'session-1'

    def logout(self):
        return True

    def dns_zone_get(self, primary_id):
        origin = primary_id['origin']
        if '%' in origin:
            # ISPConfig matches a filter value that holds "%" as a pattern (SQL LIKE).
            pattern = re.compile('.*'.join(re.escape(part) for part in origin.split('%')) + '$', re.I)
            return [zone for zone in self.zones.values() if pattern.match(zone['origin'])]
        return [zone for zone in self.zones.values() if zone['origin'].lower() == origin.lower()]

    def dns_zone_add(self, client_id, params):
        self.last_id += 1
        # ISPConfig stores an empty string for a text field that is not sent.
        self.zones[self.last_id] = self.row(params, id=str(self.last_id), dnssec_algo=params.get('dnssec_algo', ''),
                                            dnssec_initialized='N')
        self.owners[self.last_id] = client_id
        return self.last_id

    def dns_zone_update(self, client_id, primary_id, params):
        self.zones[int(primary_id)].update(self.row(params))
        if client_id > 0:
            # ISPConfig hands the zone to the client an update is made for.
            self.owners[int(primary_id)] = client_id
        return 1

    def dns_zone_delete(self, primary_id):
        del self.zones[int(primary_id)]
        return 1

    def dns_rr_get_all_by_zone(self, zone_id):
        return [record for record in self.records.values() if record['zone'] == str(zone_id)]

    def rr(self, rr_type, action, update_serial, client_id=0, primary_id=None, params=None):
        assert update_serial is True
        if action == 'add':
            if rr_type == 'A' and not re.match(r'[0-9.]+$', params['data']):
                # ISPConfig ends every form error with a line break tag.
                raise LookupError('ip_error_wrong<br />\r\n')
            self.last_id += 1
            self.records[self.last_id] = self.row(params, id=str(self.last_id), type=rr_type)
            return self.last_id
        if action == 'update':
            self.records[int(primary_id)].update(self.row(params))
        else:
            del self.records[int(primary_id)]
        return 1


@pytest.fixture
def api(monkeypatch):
    fake = FakeAPI()
    monkeypatch.setattr(ispconfig, 'open_url', fake.open_url)
    return fake


def run(monkeypatch, module, check=False, password='secret', **args):
    """Run a module with its real argument defaults and return what it hands to exit_json."""
    class FakeModule:
        check_mode = check

        def __init__(self, spec, **kwargs):
            self.params = dict((key, option.get('default')) for key, option in spec.items())
            self.params.update(api_url='https://panel.example.com:8080/remote/json.php',
                               api_username='ansible', api_password=password, **args)

        def exit_json(self, **result):
            raise Exit(result)

        def fail_json(self, **result):
            error = Fail(result['msg'])
            error.result = result
            raise error

    monkeypatch.setattr(module, 'AnsibleModule', FakeModule)
    with pytest.raises(Exit) as result:
        module.main()
    return result.value.args[0]


def test_zone_create_is_idempotent_and_unsigned(monkeypatch, api):
    assert run(monkeypatch, dns_zone, check=True, **ZONE)['changed'] is True
    assert api.zones == {}

    result = run(monkeypatch, dns_zone, **ZONE)
    assert result['changed'] is True and result['zone_id'] == 1
    zone = api.zones[1]
    assert (zone['origin'], zone['ns'], zone['mbox']) == ('app.example.com.', 'ns1.example.com.', 'hostmaster.example.com.')
    assert zone['dnssec_wanted'] == 'N' and zone['server_id'] == '1' and len(zone['serial']) == 10
    assert api.calls[-1] == 'logout'

    assert run(monkeypatch, dns_zone, **ZONE)['changed'] is False


def test_zone_change_raises_the_serial(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    serial = int(api.zones[1]['serial'])
    result = run(monkeypatch, dns_zone, ttl=300, **ZONE)
    assert result['changed'] is True
    assert (result['diff']['before']['ttl'], result['diff']['after']['ttl']) == ('3600', '300')
    assert int(api.zones[1]['serial']) == serial + 1


def test_zone_absent(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    result = run(monkeypatch, dns_zone, name='app.example.com', state='absent')
    assert result['changed'] is True
    assert result['diff']['before']['origin'] == 'app.example.com.' and result['diff']['after'] == {}
    assert api.zones == {}
    assert run(monkeypatch, dns_zone, name='app.example.com', state='absent')['changed'] is False


def test_zone_name_with_wildcard_never_matches_another_zone(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    assert run(monkeypatch, dns_zone, name='%', state='absent')['changed'] is False
    assert run(monkeypatch, dns_zone, name='%.example.com', state='absent')['changed'] is False
    assert list(api.zones) == [1]

    with pytest.raises(Fail, match='does not exist'):
        run(monkeypatch, dns_record, zone='%', name='app.example.com', type='A', values=['192.0.2.10'])
    assert api.records == {}


@pytest.mark.parametrize('origin', ['app.example.com', 'App.Example.com.'])
def test_zone_stored_in_another_spelling_is_refused(monkeypatch, api, origin):
    run(monkeypatch, dns_zone, **ZONE)
    api.zones[1]['origin'] = origin
    stored = dict(api.zones[1])
    for module, args in ((dns_zone, ZONE),
                         (dns_zone, dict(name='app.example.com', state='absent')),
                         (dns_record, dict(type='A', values=['192.0.2.10'], **APEX))):
        with pytest.raises(Fail, match='is stored as "%s"' % origin):
            run(monkeypatch, module, **args)
        assert api.calls[-1] == 'logout'
    assert api.zones == {1: stored} and api.records == {}


def test_signed_zone_gets_an_algorithm(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    assert api.zones[1]['dnssec_algo'] == ''

    assert run(monkeypatch, dns_zone, dnssec=True, **ZONE)['changed'] is True
    assert (api.zones[1]['dnssec_wanted'], api.zones[1]['dnssec_algo']) == ('Y', 'ECDSAP256SHA256')
    assert run(monkeypatch, dns_zone, dnssec=True, **ZONE)['changed'] is False

    # An algorithm that is already set stays.
    api.zones[1]['dnssec_algo'] = 'OTHER'
    assert run(monkeypatch, dns_zone, dnssec=True, **ZONE)['changed'] is False
    assert api.zones[1]['dnssec_algo'] == 'OTHER'

    run(monkeypatch, dns_zone, name='signed.example.com', ns='ns1.example.com', mbox='hostmaster.example.com', dnssec=True)
    assert api.zones[2]['dnssec_algo'] == 'ECDSAP256SHA256'

    # A zone that ISPConfig has signed without a stored algorithm is not given one.
    api.zones[1].update(dnssec_algo='', dnssec_initialized='Y')
    with pytest.raises(Fail, match='no DNSSEC algorithm stored'):
        run(monkeypatch, dns_zone, dnssec=True, **ZONE)
    assert api.zones[1]['dnssec_algo'] == '' and api.calls[-1] == 'logout'


def test_zone_owner_is_only_set_on_create(monkeypatch, api):
    run(monkeypatch, dns_zone, client_id=5, **ZONE)
    assert api.owners[1] == 5
    assert run(monkeypatch, dns_zone, client_id=7, ttl=300, **ZONE)['changed'] is True
    assert api.zones[1]['ttl'] == '300' and api.owners[1] == 5


def test_records_follow_values(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    record = dict(type='NS', **APEX)

    def stored():
        return sorted((r['name'], r['type'], r['data'], r['ttl']) for r in api.records.values())

    assert run(monkeypatch, dns_record, check=True, values=['ns1.example.com'], **record)['changed'] is True
    assert stored() == []

    assert run(monkeypatch, dns_record, values=['ns1.example.com', 'ns2.example.com.'], **record)['changed'] is True
    assert stored() == [('app.example.com.', 'NS', 'ns1.example.com.', '3600'),
                        ('app.example.com.', 'NS', 'ns2.example.com.', '3600')]
    assert run(monkeypatch, dns_record, values=['ns2.example.com', 'ns1.example.com'], **record)['changed'] is False

    # Another type on the same name stays untouched.
    run(monkeypatch, dns_record, type='A', values=['192.0.2.10'], **APEX)
    assert run(monkeypatch, dns_record, values=['ns1.example.com'], ttl=300, **record)['changed'] is True
    assert stored() == [('app.example.com.', 'A', '192.0.2.10', '3600'),
                        ('app.example.com.', 'NS', 'ns1.example.com.', '300')]

    assert run(monkeypatch, dns_record, state='absent', **record)['changed'] is True
    assert stored() == [('app.example.com.', 'A', '192.0.2.10', '3600')]


def test_record_with_relative_name_from_the_panel(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    api.records[9] = dict(id='9', zone='1', name='www', type='A', data='192.0.2.10', ttl='3600', active='Y')
    args = dict(zone='app.example.com', name='www.app.example.com', type='A', values=['192.0.2.10'])
    assert run(monkeypatch, dns_record, **args)['changed'] is False


def test_ns_target_is_compared_without_case(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    api.records[9] = dict(id='9', zone='1', name='app.example.com.', type='NS', data='NS1.Example.com.', ttl='3600', active='Y')
    assert run(monkeypatch, dns_record, type='NS', values=['ns1.example.com'], **APEX)['changed'] is False
    assert list(api.records) == [9]


def test_record_without_its_zone(monkeypatch, api):
    args = dict(type='A', values=['192.0.2.10'], **APEX)
    result = run(monkeypatch, dns_record, check=True, **args)
    assert result['changed'] is True and 'assumes' in result['msg']

    with pytest.raises(Fail, match='does not exist') as failure:
        run(monkeypatch, dns_record, **args)
    assert failure.value.result['changed'] is False

    # Nothing to delete is not an error.
    assert run(monkeypatch, dns_record, type='A', state='absent', **APEX)['changed'] is False
    assert run(monkeypatch, dns_record, check=True, type='A', state='absent', **APEX)['changed'] is False


def test_failure_inside_a_record_set_reports_the_change(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    with pytest.raises(Fail, match='dns_a_add: ip_error_wrong$') as failure:
        run(monkeypatch, dns_record, type='A', values=['192.0.2.10', 'not-an-address'], **APEX)
    assert failure.value.result['changed'] is True
    assert [record['data'] for record in api.records.values()] == ['192.0.2.10']
    assert api.calls[-1] == 'logout'


def test_rejected_first_write_is_no_change(monkeypatch, api):
    run(monkeypatch, dns_zone, **ZONE)
    with pytest.raises(Fail, match='dns_a_add: ip_error_wrong$') as failure:
        run(monkeypatch, dns_record, type='A', values=['not-an-address'], **APEX)
    assert failure.value.result['changed'] is False
    assert api.records == {}


def test_api_error_message_reaches_the_user(monkeypatch, api):
    with pytest.raises(Fail, match='login: The login failed'):
        run(monkeypatch, dns_zone, password='wrong', **ZONE)

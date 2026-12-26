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
from ansible_collections.vmpr.ispconfig.plugins.modules import (
    dns_record, dns_zone, web_aliasdomain, web_database, web_database_user, web_domain)

ZONE = dict(name='app.example.com', ns='ns1.example.com', mbox='hostmaster.example.com')
APEX = dict(zone='app.example.com', name='app.example.com')
SITE = dict(domain_id='51', type='vhost', domain='app.example.com', sys_groupid='2', active='y', ssl='y', ssl_letsencrypt='y',
            server_id='1', directive_snippets_id='0',
            rewrite_to_https='n', php='php-fpm', log_retention='10', pm_max_children='7', pm_start_servers='3',
            pm_min_spare_servers='2', pm_max_spare_servers='4', apache_directives='ProxyPass / http://192.0.2.10/\r\n')


WARNINGS = []


class Exit(Exception):
    pass


class Fail(Exception):
    pass


class FakeAPI:
    """Stands in for remote/json.php and keeps zones, records and websites the way the ISPConfig database returns them."""

    def __init__(self):
        self.zones, self.records, self.sites, self.owners, self.calls, self.last_id = {}, {}, {}, {}, [], 0
        self.databases, self.database_users, self.backups, self.pending, self.requests = {}, {}, {}, set(), []
        # ISPConfig deletes the backups it was asked to delete in its next server run: here once the list was read
        # this many times after the order.
        self.server_run_after, self.reads = 1, 0

    def open_url(self, url, data=None, **kwargs):
        method, body = url.split('?')[1], json.loads(data)
        self.calls.append(method)
        self.requests.append((method, body))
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

    @staticmethod
    def select(rows, where):
        # ISPConfig matches a filter value that holds "%" as a pattern (SQL LIKE), any other value as it is, both without case.
        def hit(stored, value):
            return re.match('.*'.join(re.escape(part) for part in value.split('%')) + '$', stored, re.I)
        return [row for row in rows if all(hit(row[key], value) for key, value in where.items())]

    def dns_zone_get(self, primary_id):
        return self.select(self.zones.values(), primary_id)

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

    def sites_web_domain_get(self, primary_id):
        # ISPConfig never hands out the statistics password.
        return [dict((key, value) for key, value in row.items() if key != 'stats_password')
                for row in self.select(self.sites.values(), primary_id)]

    def sites_web_domain_update(self, client_id, primary_id, params):
        if re.match('Include', params.get('apache_directives', '')):
            # ISPConfig names the refused lines after the error text.
            raise LookupError('apache_directive_blocked_error<br>\r\n Include /etc/passwd<br />')
        # ISPConfig puts its own defaults in place of these fields when an update does not send them.
        defaults = dict(log_retention=30, pm_max_children=10, pm_start_servers=2, pm_min_spare_servers=1, pm_max_spare_servers=5)
        self.sites[int(primary_id)].update(self.row(dict(defaults, **params)))
        if client_id > 0:
            # ISPConfig hands the website to the client an update is made for.
            self.sites[int(primary_id)]['sys_groupid'] = 'group of client %d' % client_id
        return 1

    def sites_web_domain_add(self, client_id, params, readonly=None):
        if any(row['domain'] == params['domain'] for row in self.sites.values()):
            raise LookupError('domain_error_unique<br />\r\n')
        if params.get('ssl') == 'y' and params.get('ssl_letsencrypt') == 'y':
            raise LookupError("A website that does not exist yet can not get a Let's Encrypt certificate.")
        # The API fills in nothing: an empty or missing value of these fields is refused.
        for key in ('server_id', 'hd_quota', 'traffic_quota', 'allow_override', 'pm_process_idle_timeout', 'pm_max_requests',
                    'http_port', 'https_port'):
            value = str(params.get(key, ''))
            if value == '' or (value == '0' and key in ('server_id', 'http_port', 'https_port')):
                raise LookupError('%s_error_empty<br />\r\n' % key)
        # A value of a select field has to be one of its choices: an empty country is none, nor is an empty address.
        choices = dict(((key, kind) for key, kind in web_domain.SETTINGS.items() if isinstance(kind, list)),
                       type=['vhost'], vhost_type=['name', 'ip'], ip_address=['*'], ssl_country=['DE', 'AU'], parent_domain_id=[0])
        for key, kind in choices.items():
            if key in params and str(params[key]) not in [str(choice) for choice in kind]:
                raise LookupError('err_invalid_option %s<br />\r\n' % key)
        self.last_id += 1
        # ISPConfig stores an empty string for a field that is not sent and derives the Linux user and the folder.
        row = dict(dict.fromkeys(web_domain.SETTINGS, ''), directive_snippets_id='0', **self.row(params))
        row.update(domain_id=str(self.last_id), system_user='web%d' % self.last_id, system_group='client%d' % client_id,
                   sys_groupid='group of client %d' % client_id if client_id > 0 else '1')
        self.sites[self.last_id] = row
        return self.last_id

    def sites_web_domain_delete(self, primary_id):
        del self.sites[int(primary_id)]
        for database in self.databases.values():
            if database['parent_domain_id'] == str(primary_id):
                # ISPConfig keeps the databases of a deleted website and leaves them without one.
                database['parent_domain_id'] = '0'
        # The records of the backups go with the website, their files stay and can not be deleted through ISPConfig then.
        self.orphaned_files = [key for key, backup in self.backups.items() if backup['parent_domain_id'] == str(primary_id)]
        self.backups = dict((key, backup) for key, backup in self.backups.items() if key not in self.orphaned_files)
        return 1

    def sites_web_domain_backup_list(self, site_id=None):
        if self.pending:
            self.reads += 1
            if self.reads >= self.server_run_after:
                self.backups = dict((key, backup) for key, backup in self.backups.items() if key not in self.pending)
                self.pending, self.reads = set(), 0
        return [backup for backup in self.backups.values() if site_id is None or backup['parent_domain_id'] == str(site_id)]

    def sites_web_domain_backup(self, primary_id, action_type):
        assert action_type == 'backup_delete' and int(primary_id) in self.backups
        if int(primary_id) in self.pending:
            raise LookupError('There is already a pending backup_delete action')
        self.pending.add(int(primary_id))
        return True

    def sites_database_get(self, primary_id):
        return self.select(self.databases.values(), primary_id)

    def sites_database_delete(self, primary_id):
        del self.databases[int(primary_id)]
        return 1

    def sites_database_user_get(self, primary_id):
        return self.select(self.database_users.values(), primary_id)

    def sites_database_user_delete(self, primary_id):
        del self.database_users[int(primary_id)]
        for database in self.databases.values():
            for column in ('database_user_id', 'database_ro_user_id'):
                if database[column] == str(primary_id):
                    # The API deletes a user that is in use and leaves its databases without one.
                    database[column] = None
        return 1

    def sites_web_aliasdomain_get(self, primary_id):
        # ISPConfig only returns rows of the type alias, whatever the filter says.
        return self.select(self.sites.values(), dict(primary_id, type='alias'))

    def sites_web_aliasdomain_add(self, client_id, params):
        if any(row['domain'] == params['domain'] for row in self.sites.values()):
            raise LookupError('domain_error_unique<br />\r\n')
        self.last_id += 1
        # ISPConfig gives a new record to the administrator when it is not made for a client.
        self.sites[self.last_id] = self.row(params, domain_id=str(self.last_id), sys_groupid='1')
        return self.last_id

    def sites_web_aliasdomain_update(self, client_id, primary_id, params):
        alias = self.sites[int(primary_id)]
        if alias['type'] != 'alias':
            raise LookupError('The ID is not the ID of a web domain record of the type alias.')
        alias.update(self.row(params))
        # ISPConfig hands an alias domain to the group of its website on every update.
        alias['sys_groupid'] = self.sites[int(alias['parent_domain_id'])]['sys_groupid']
        return 1

    def sites_web_aliasdomain_delete(self, primary_id):
        del self.sites[int(primary_id)]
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

        def warn(self, warning):
            WARNINGS.append(warning)

        def exit_json(self, **result):
            raise Exit(result)

        def fail_json(self, **result):
            error = Fail(result['msg'])
            error.result = result
            raise error

    del WARNINGS[:]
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


def test_site_settings_follow_the_options(monkeypatch, api):
    api.sites[51] = dict(SITE)
    # Another kind of row with the same domain is not a website.
    api.sites[52] = dict(SITE, domain_id='52', type='alias')
    wanted = dict(name='App.Example.com.', rewrite_to_https=True, php='no',
                  apache_directives='ProxyPass / http://192.0.2.10:3000/\nRequestHeader set X-Forwarded-Proto "https"\n')

    result = run(monkeypatch, web_domain, check=True, **wanted)
    assert result['changed'] is True and result['domain_id'] == 51
    assert result['diff']['before'] == dict(rewrite_to_https='n', php='php-fpm', apache_directives='ProxyPass / http://192.0.2.10/')
    assert api.sites[51] == SITE and 'sites_web_domain_update' not in api.calls

    assert run(monkeypatch, web_domain, **wanted)['changed'] is True
    site = api.sites[51]
    assert (site['rewrite_to_https'], site['php']) == ('y', 'no')
    assert site['apache_directives'] == 'ProxyPass / http://192.0.2.10:3000/\nRequestHeader set X-Forwarded-Proto "https"'
    # What is not given stays, also the fields ISPConfig would reset, and so does the owner.
    assert dict(site, rewrite_to_https='n', php='php-fpm', apache_directives=SITE['apache_directives']) == SITE
    assert api.sites[52] == dict(SITE, domain_id='52', type='alias') and api.calls[-1] == 'logout'

    assert run(monkeypatch, web_domain, **wanted)['changed'] is False
    assert api.calls.count('sites_web_domain_update') == 1

    assert run(monkeypatch, web_domain, name='app.example.com', active=False, log_retention=30)['changed'] is True
    assert (site['active'], site['log_retention'], site['pm_max_children']) == ('n', '30', '7')


def test_site_text_from_the_panel_is_no_difference(monkeypatch, api):
    api.sites[51] = dict(SITE, apache_directives='ProxyPass / http://192.0.2.10/\r\nProxyPreserveHost On\r\n')
    result = run(monkeypatch, web_domain, name='app.example.com',
                 apache_directives='ProxyPass / http://192.0.2.10/\nProxyPreserveHost On\n')
    assert result['changed'] is False and 'sites_web_domain_update' not in api.calls


@pytest.mark.parametrize('name, count', [('other.example.com', 0), ('%', 0), ('%.example.com', 0), ('app.example.com', 2)])
def test_site_must_exist_exactly_once(monkeypatch, api, name, count):
    api.sites[51] = dict(SITE)
    if count == 2:
        api.sites[53] = dict(SITE, domain_id='53')
    for check in (True, False):
        # A website that does not exist is never created without a client, so a mistyped name stays an error.
        with pytest.raises(Fail, match='ISPConfig has 2 websites named ' if count else 'ISPConfig has no website named '):
            run(monkeypatch, web_domain, check=check, name=name, active=False)
    assert api.sites == ({51: SITE, 53: dict(SITE, domain_id='53')} if count == 2 else {51: SITE}) and api.calls[-1] == 'logout'
    assert 'sites_web_domain_add' not in api.calls


def test_site_directives_refused_by_ispconfig(monkeypatch, api):
    api.sites[51] = dict(SITE)
    with pytest.raises(Fail, match='sites_web_domain_update: apache_directive_blocked_error, Include /etc/passwd$') as failure:
        run(monkeypatch, web_domain, name='app.example.com', apache_directives='Include /etc/passwd')
    assert failure.value.result.get('changed', False) is False
    assert api.sites[51] == SITE and api.calls[-1] == 'logout'


def test_site_with_a_directive_snippet_keeps_its_directives(monkeypatch, api):
    api.sites[51] = dict(SITE, directive_snippets_id='3')
    for check in (True, False):
        with pytest.raises(Fail, match='uses a directive snippet'):
            run(monkeypatch, web_domain, check=check, name='app.example.com', apache_directives='ProxyPreserveHost On')
    assert api.sites[51] == dict(SITE, directive_snippets_id='3')
    # Other settings of such a website can be changed.
    assert run(monkeypatch, web_domain, name='app.example.com', active=False)['changed'] is True


# The fields of web_vhost_domain.tform.php in ISPConfig 3.3, and the ones that have no option: they say which website it
# is (domain, server_id), what kind of record (type, parent_domain_id, vhost_type), or ISPConfig derives them (document_root).
FORM_FIELDS = set((
    'server_id ip_address ipv6_address domain type parent_domain_id vhost_type hd_quota traffic_quota cgi ssi suexec '
    'errordocs subdomain ssl ssl_letsencrypt php server_php_id perl ruby python enable_pagespeed active web_folder '
    'redirect_type redirect_path seo_redirect rewrite_rules rewrite_to_https ssl_state ssl_locality ssl_organisation '
    'ssl_organisation_unit ssl_country ssl_domain ssl_key ssl_request ssl_cert ssl_bundle ssl_action stats_password '
    'stats_type backup_interval backup_copies backup_excludes backup_format_web backup_format_db backup_encrypt '
    'backup_password document_root system_user system_group allow_override proxy_protocol php_fpm_use_socket '
    'php_fpm_chroot pm pm_max_children pm_start_servers pm_min_spare_servers pm_max_spare_servers '
    'pm_process_idle_timeout pm_max_requests disable_symlinknotowner php_open_basedir custom_php_ini apache_directives '
    'nginx_directives proxy_directives added_date added_by http_port https_port log_retention '
    'jailkit_chroot_app_sections jailkit_chroot_app_programs delete_unused_jailkit').split())
NO_OPTION = set(('server_id', 'domain', 'type', 'parent_domain_id', 'vhost_type', 'document_root'))
# The fields of web_childdomain.tform.php for an alias domain; server_id follows the website.
ALIAS_FORM_FIELDS = set(('server_id domain type parent_domain_id redirect_type redirect_path ssl_letsencrypt_exclude active '
                         'subdomain seo_redirect proxy_directives').split())


def test_site_has_an_option_for_every_form_field():
    assert set(web_domain.SETTINGS) == FORM_FIELDS - NO_OPTION
    assert set(web_aliasdomain.SETTINGS) == ALIAS_FORM_FIELDS - set(('server_id', 'domain', 'type', 'parent_domain_id'))


def test_site_every_setting_is_written_the_way_ispconfig_stores_it(monkeypatch, api):
    wanted, stored = dict(name='app.example.com'), {}
    for name, kind in web_domain.SETTINGS.items():
        if isinstance(kind, tuple):
            wanted[name], stored[name] = True, kind[0]
        elif isinstance(kind, list):
            wanted[name], stored[name] = kind[-1], str(kind[-1])
        elif kind == 'int':
            wanted[name], stored[name] = 42, '42'
        else:
            wanted[name] = 'value of %s  \nsecond line\n' % name
            # A key or a password is stored as given, any other text without white space at the ends of its lines.
            stored[name] = wanted[name] if name in web_domain.SECRETS else 'value of %s\nsecond line' % name
    # ISPConfig holds NULL in fields that were never saved, and a website that is switched off.
    api.sites[51] = dict(dict.fromkeys(web_domain.SETTINGS), domain_id='51', type='vhost', domain='app.example.com',
                         directive_snippets_id='0', sys_groupid='2', **dict((key, '1') for key in web_domain.RESET_WHEN_NOT_SENT))

    result = run(monkeypatch, web_domain, **wanted)
    assert result['changed'] is True
    assert set(result['diff']['after']) == set(web_domain.SETTINGS) - set(web_domain.SECRETS)
    assert dict((key, api.sites[51][key]) for key in stored) == stored and api.sites[51]['sys_groupid'] == '2'

    # The statistics password can not be read back, every other setting is the same on the second run.
    del wanted['stats_password']
    assert run(monkeypatch, web_domain, **wanted)['changed'] is False
    result = run(monkeypatch, web_domain, check=True, name='app.example.com', stats_password='secret words')
    assert result['changed'] is True and result['diff'] == dict(before={}, after={})


def test_site_empty_value_matches_a_field_that_was_never_saved(monkeypatch, api):
    api.sites[51] = dict(SITE, seo_redirect=None, redirect_type=None, subdomain='none', errordocs='0', ssl_key=None)
    result = run(monkeypatch, web_domain, name='app.example.com', seo_redirect='', redirect_type='', subdomain='none',
                 errordocs=False, ssl_key='')
    assert result['changed'] is False and 'sites_web_domain_update' not in api.calls

    result = run(monkeypatch, web_domain, name='app.example.com', subdomain='www', seo_redirect='www_to_non_www', errordocs=True)
    assert result['diff'] == dict(before=dict(subdomain='none', seo_redirect='', errordocs='0'),
                                  after=dict(subdomain='www', seo_redirect='www_to_non_www', errordocs='1'))
    assert api.sites[51]['errordocs'] == '1' and api.sites[51]['pm_max_children'] == '7'


def test_site_secrets_are_sent_and_compared_as_given(monkeypatch, api):
    api.sites[51] = dict(SITE, backup_password='words', ssl_key='key\r\n')
    assert run(monkeypatch, web_domain, name='app.example.com', backup_password='words', ssl_key='key\r\n')['changed'] is False

    result = run(monkeypatch, web_domain, name='app.example.com', backup_password=' words ', ssl_key='key\n')
    assert result['changed'] is True and result['diff'] == dict(before={}, after={})
    assert (api.sites[51]['backup_password'], api.sites[51]['ssl_key']) == (' words ', 'key\n')
    assert run(monkeypatch, web_domain, name='app.example.com', backup_password=' words ', ssl_key='key\n')['changed'] is False


def test_database_error_is_reported_without_its_statement(monkeypatch, api):
    api.sites[51] = dict(SITE)

    def database_error(**call):
        # ISPConfig puts the statement with every field of the record behind the error text of the database.
        raise LookupError("Data too long for column 'redirect_path' at row 1 UPDATE `web_domain` SET `redirect_path` = 'x', "
                          "`ssl_key` = 'stored private key', `backup_password` = 'stored words' WHERE domain_id = 51")

    monkeypatch.setattr(api, 'sites_web_domain_update', database_error)
    with pytest.raises(Fail, match='^sites_web_domain_update: ISPConfig reports a database error') as failure:
        run(monkeypatch, web_domain, name='app.example.com', redirect_path='x')
    assert not re.search('stored|ssl_key|redirect_path', str(failure.value.result))


def test_site_create_defaults_are_values_ispconfig_stores():
    assert set(web_domain.CREATE_DEFAULTS) | set(web_domain.NO_CREATE_DEFAULT) == set(web_domain.SETTINGS)
    assert not set(web_domain.CREATE_DEFAULTS) & set(web_domain.NO_CREATE_DEFAULT)
    for name, value in web_domain.CREATE_DEFAULTS.items():
        kind = web_domain.SETTINGS[name]
        if isinstance(kind, tuple):
            assert value in (True, False), name
        elif isinstance(kind, list):
            assert value in kind, name
        else:
            assert isinstance(value, int if kind == 'int' else str) and not isinstance(value, bool), name
    # ISPConfig refuses a new website without these.
    for name in ('hd_quota', 'traffic_quota', 'allow_override', 'pm_process_idle_timeout', 'pm_max_requests'):
        assert web_domain.CREATE_DEFAULTS[name] != ''
    assert web_domain.CREATE_DEFAULTS['http_port'] > 0 and web_domain.CREATE_DEFAULTS['https_port'] > 0
    # Which PHP modes a server allows is its own setting, off is the one that is not refused.
    assert web_domain.CREATE_DEFAULTS['php'] == 'no'


def test_site_is_created_for_a_client(monkeypatch, api):
    wanted = dict(name='New.Example.com.', client_id=3, php='no', subdomain='none', log_retention=10,
                  apache_directives='ProxyPass / http://192.0.2.10:3000/\n')

    result = run(monkeypatch, web_domain, check=True, **wanted)
    assert result['changed'] is True and 'domain_id' not in result and api.sites == {}
    assert result['diff']['before'] == {} and result['diff']['after']['domain'] == 'new.example.com'
    assert 'sites_web_domain_add' not in api.calls

    result = run(monkeypatch, web_domain, **wanted)
    site = api.sites[result['domain_id']]
    assert result['changed'] is True and api.calls.count('sites_web_domain_add') == 1
    assert (site['domain'], site['type'], site['parent_domain_id'], site['vhost_type'], site['server_id']) == \
        ('new.example.com', 'vhost', '0', 'name', '1')
    assert (site['php'], site['subdomain'], site['log_retention'], site['active']) == ('no', 'none', '10', 'y')
    assert site['apache_directives'] == 'ProxyPass / http://192.0.2.10:3000/'
    # What is not given is the default of the form in the way ISPConfig stores it, nothing is left to the API.
    assert (site['hd_quota'], site['suexec'], site['errordocs'], site['ssl'], site['backup_interval'], site['http_port']) == \
        ('-1', 'y', '0', 'n', 'none', '80')
    assert (site['proxy_protocol'], site['ip_address'], site['pm_max_children']) == ('n', '*', '10')
    assert site['sys_groupid'] == 'group of client 3' and site['added_by'] == 'ansible' and re.match(r'\d{4}-\d\d-\d\d$', site['added_date'])
    sent = [body for method, body in api.requests if method == 'sites_web_domain_add'][0]
    assert sent['client_id'] == 3 and not set(sent['params']) & set(web_domain.NO_CREATE_DEFAULT) - set(('added_date', 'added_by'))
    assert set(sent['params']) == (set(web_domain.SETTINGS) - set(web_domain.NO_CREATE_DEFAULT)) | set(
        ('added_date', 'added_by', 'domain', 'type', 'parent_domain_id', 'vhost_type', 'server_id'))

    # The second run finds the website and has nothing to do, and the create options are not compared.
    wanted.update(client_id=0, server_id=2)
    result = run(monkeypatch, web_domain, **wanted)
    assert result['changed'] is False and api.calls.count('sites_web_domain_add') == 1
    assert site['sys_groupid'] == 'group of client 3' and site['server_id'] == '1'
    assert 'sites_web_domain_update' not in api.calls


def test_site_create_with_lets_encrypt_takes_two_steps(monkeypatch, api):
    wanted = dict(name='shop.example.com', client_id=0, server_id=2, php='no', ssl=True, ssl_letsencrypt=True,
                  rewrite_to_https=True, log_retention=10, pm_max_children=7, ssl_country='DE', backup_password='words')
    result = run(monkeypatch, web_domain, **wanted)
    site = api.sites[result['domain_id']]
    methods = [method for method in api.calls if method.startswith('sites_web_domain_') and method != 'sites_web_domain_get']
    assert methods == ['sites_web_domain_add', 'sites_web_domain_update']
    assert (site['ssl'], site['ssl_letsencrypt'], site['rewrite_to_https'], site['server_id']) == ('y', 'y', 'y', '2')
    # The update keeps what ISPConfig would reset, and the owner.
    assert (site['log_retention'], site['pm_max_children'], site['pm_start_servers'], site['sys_groupid']) == ('10', '7', '2', '1')
    assert (site['ssl_country'], site['backup_password']) == ('DE', 'words') and 'backup_password' not in result['diff']['after']
    assert run(monkeypatch, web_domain, **wanted)['changed'] is False and len(api.sites) == 1

    # A website whose second step failed is stored: the failure reports the change, the next run switches both on.
    def no_answer(**call):
        raise LookupError('no answer')

    wanted['name'] = 'second.example.com'
    update = api.sites_web_domain_update
    monkeypatch.setattr(api, 'sites_web_domain_update', no_answer)
    with pytest.raises(Fail, match='sites_web_domain_update: no answer') as failure:
        run(monkeypatch, web_domain, **wanted)
    second = api.sites[failure.value.result['domain_id']]
    assert failure.value.result['changed'] is True and (second['ssl'], second['ssl_letsencrypt']) == ('n', 'n')
    monkeypatch.setattr(api, 'sites_web_domain_update', update)
    assert run(monkeypatch, web_domain, **wanted)['changed'] is True
    assert (second['ssl'], second['ssl_letsencrypt'], second['log_retention']) == ('y', 'y', '10')


def test_site_create_refused_by_ispconfig_is_no_change(monkeypatch, api):
    api.sites[52] = dict(SITE, domain_id='52', type='alias', domain='taken.example.com')
    with pytest.raises(Fail, match='sites_web_domain_add: domain_error_unique$') as failure:
        run(monkeypatch, web_domain, name='taken.example.com', client_id=1)
    assert failure.value.result['changed'] is False and 'domain_id' not in failure.value.result and len(api.sites) == 1
    with pytest.raises(Fail, match='sites_web_domain_add: err_invalid_option ssl_country$'):
        run(monkeypatch, web_domain, name='new.example.com', client_id=1, ssl_country='')


def backup(backup_id, site):
    return dict(backup_id=str(backup_id), parent_domain_id=str(site), backup_type='web', filename='web%s.tar.gz' % backup_id)


def test_site_absent_deletes_backups_first(monkeypatch, api):
    monkeypatch.setattr(web_domain.time, 'sleep', lambda seconds: None)
    api.sites[51], api.sites[61] = dict(SITE), dict(SITE, domain_id='61', domain='other.example.com')
    api.backups = {7: backup(7, 51), 8: backup(8, 51), 9: backup(9, 61)}
    api.server_run_after = 3
    assert run(monkeypatch, web_domain, name='gone.example.com', state='absent', delete_backups=True)['changed'] is False

    result = run(monkeypatch, web_domain, check=True, name='App.Example.com.', state='absent', delete_backups=True)
    assert result['changed'] is True and result['diff'] == dict(before=dict(domain='app.example.com', backups=2), after={})
    assert set(api.sites) == set((51, 61)) and not api.pending and not WARNINGS

    # A deletion that an earlier run has ordered and ISPConfig has not done yet is not ordered again.
    api.pending.add(7)
    result = run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True)
    assert result['changed'] is True and result['domain_id'] == 51
    assert set(api.sites) == set((61,)) and api.backups == {9: backup(9, 61)} and api.orphaned_files == []
    order = [method for method in api.calls if method in ('sites_web_domain_backup', 'sites_web_domain_delete')]
    assert order[-3:] == ['sites_web_domain_backup', 'sites_web_domain_backup', 'sites_web_domain_delete']
    assert run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True)['changed'] is False


def test_site_absent_keeps_the_website_while_backups_are_left(monkeypatch, api):
    clock = [0]
    monkeypatch.setattr(web_domain.time, 'time', lambda: clock[0])
    monkeypatch.setattr(web_domain.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    api.sites[51], api.backups, api.server_run_after = dict(SITE), {7: backup(7, 51)}, 1000
    for check in (True, False):
        with pytest.raises(Fail, match='has 1 backups') as failure:
            run(monkeypatch, web_domain, check=check, name='app.example.com', state='absent')
        assert failure.value.result['changed'] is False and not api.pending

    with pytest.raises(Fail, match='1 of 1 backups of website app.example.com are still there after 60 seconds') as failure:
        run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True, wait_timeout=60)
    # The order is given, the website stays.
    assert failure.value.result['changed'] is True and failure.value.result['domain_id'] == 51
    assert api.sites == {51: SITE} and api.pending == set((7,)) and 'sites_web_domain_delete' not in api.calls
    assert clock[0] == 60 and api.calls[-1] == 'logout'

    api.server_run_after = 1
    assert run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True)['changed'] is True
    assert api.sites == {} and api.backups == {}


def test_site_absent_never_leaves_a_database_without_its_website(monkeypatch, api):
    api.sites[51] = dict(SITE)
    api.databases = {4: dict(database_id='4', database_name='c3shop', parent_domain_id='51', database_user_id='6',
                             database_ro_user_id='0'),
                     5: dict(database_id='5', database_name='c3other', parent_domain_id='510', database_user_id='7',
                             database_ro_user_id='6')}
    api.database_users = {6: dict(database_user_id='6', database_user='c3shop'), 7: dict(database_user_id='7', database_user='c3other')}
    databases, users = dict(api.databases), dict(api.database_users)

    with pytest.raises(Fail, match='Website app.example.com still has the databases c3shop, delete them first.$'):
        run(monkeypatch, web_domain, name='app.example.com', state='absent')
    with pytest.raises(Fail, match='Database user c3shop is still used by the databases c3other, c3shop, delete them first.$'):
        run(monkeypatch, web_database_user, name='c3shop', state='absent')
    assert (api.sites, api.databases, api.database_users) == ({51: SITE}, databases, users)

    # In check mode the three tasks of a removal run through, although none of them deletes anything.
    assert run(monkeypatch, web_database, check=True, name='c3shop', state='absent')['changed'] is True
    assert run(monkeypatch, web_database_user, check=True, name='c3shop', state='absent')['changed'] is True
    assert len(WARNINGS) == 1 and 'still used by the databases c3other, c3shop' in WARNINGS[0]
    assert run(monkeypatch, web_domain, check=True, name='app.example.com', state='absent')['changed'] is True
    assert len(WARNINGS) == 1 and 'still has the databases c3shop' in WARNINGS[0]
    assert (api.sites, api.databases, api.database_users) == ({51: SITE}, databases, users)

    result = run(monkeypatch, web_database, name='c3shop', state='absent')
    assert result['changed'] is True and result['database_id'] == 4 and set(api.databases) == set((5,))
    # The user is still the read-only user of another database.
    with pytest.raises(Fail, match='still used by the databases c3other, delete them first.$'):
        run(monkeypatch, web_database_user, name='c3shop', state='absent')
    api.databases[5]['database_ro_user_id'] = '0'
    result = run(monkeypatch, web_database_user, name='c3shop', state='absent')
    assert result['changed'] is True and result['database_user_id'] == 6 and set(api.database_users) == set((7,))
    assert run(monkeypatch, web_domain, name='app.example.com', state='absent')['changed'] is True
    assert api.sites == {} and api.databases[5] == dict(databases[5], database_ro_user_id='0') and not WARNINGS

    for module in (web_database, web_database_user):
        assert run(monkeypatch, module, name='c3shop', state='absent')['changed'] is False


def test_database_and_user_are_found_by_their_exact_name(monkeypatch, api):
    api.databases = {4: dict(database_id='4', database_name='c3shop', parent_domain_id='51', database_user_id='6', database_ro_user_id='0'),
                     5: dict(database_id='5', database_name='c3shop2', parent_domain_id='51', database_user_id='6', database_ro_user_id='0')}
    api.database_users = {6: dict(database_user_id='6', database_user='c3shop'), 7: dict(database_user_id='7', database_user='c3shop')}
    for name in ('c3shop%', 'C3SHOP', 'c3sho_', '%'):
        for module in (web_database, web_database_user):
            assert run(monkeypatch, module, name=name, state='absent')['changed'] is False
    with pytest.raises(Fail, match='ISPConfig has 2 database users named c3shop.$'):
        run(monkeypatch, web_database_user, name='c3shop', state='absent')
    api.databases[5]['database_name'] = 'c3shop'
    with pytest.raises(Fail, match='ISPConfig has 2 databases named c3shop.$'):
        run(monkeypatch, web_database, name='c3shop', state='absent')
    assert len(api.databases) == 2 and len(api.database_users) == 2


def test_answer_that_is_no_list_is_not_read_as_nothing_there(monkeypatch, api):
    api.sites[51] = dict(SITE)
    monkeypatch.setattr(api, 'sites_database_get', lambda primary_id: False)
    for check in (True, False):
        with pytest.raises(Fail, match='sites_database_get: ISPConfig answered with no list of records.$'):
            run(monkeypatch, web_domain, check=check, name='app.example.com', state='absent')
    assert api.sites == {51: SITE}


ALIAS = dict(name='Example.org.', website='app.example.com')


def test_alias_create_change_move_delete(monkeypatch, api):
    api.sites[51] = dict(SITE, server_id='3')
    api.sites[52] = dict(SITE, domain_id='52', domain='other.example.com', sys_groupid='7', server_id='3')
    api.last_id = 60

    assert run(monkeypatch, web_aliasdomain, check=True, **ALIAS)['changed'] is True
    assert sorted(api.sites) == [51, 52]

    result = run(monkeypatch, web_aliasdomain, redirect_type='R=301,L', seo_redirect='*_to_www_domain_tld', **ALIAS)
    assert result['changed'] is True and result['domain_id'] == 61
    # A new alias domain gets the defaults of the form for what is not given, and the group of its website.
    assert api.sites[61] == dict(domain_id='61', type='alias', domain='example.org', server_id='3', parent_domain_id='51',
                                 sys_groupid='2', redirect_type='R=301,L', redirect_path='', subdomain='www',
                                 seo_redirect='*_to_www_domain_tld', ssl_letsencrypt_exclude='n', active='y', proxy_directives='')
    assert run(monkeypatch, web_aliasdomain, redirect_type='R=301,L', seo_redirect='*_to_www_domain_tld', **ALIAS)['changed'] is False
    # What is not given stays.
    assert run(monkeypatch, web_aliasdomain, **ALIAS)['changed'] is False

    result = run(monkeypatch, web_aliasdomain, subdomain='none', active=False, ssl_letsencrypt_exclude=True, **ALIAS)
    assert result['diff'] == dict(before=dict(subdomain='www', active='y', ssl_letsencrypt_exclude='n', parent_domain_id='51'),
                                  after=dict(subdomain='none', active='n', ssl_letsencrypt_exclude='y', parent_domain_id='51'))
    assert (api.sites[61]['subdomain'], api.sites[61]['active'], api.sites[61]['redirect_type']) == ('none', 'n', 'R=301,L')

    assert run(monkeypatch, web_aliasdomain, name='example.org', website='other.example.com')['changed'] is True
    assert (api.sites[61]['parent_domain_id'], api.sites[61]['sys_groupid']) == ('52', '7')

    assert run(monkeypatch, web_aliasdomain, check=True, name='example.org', state='absent')['changed'] is True
    assert run(monkeypatch, web_aliasdomain, name='example.org', state='absent')['changed'] is True
    assert sorted(api.sites) == [51, 52] and api.calls[-1] == 'logout'
    assert run(monkeypatch, web_aliasdomain, name='example.org', state='absent')['changed'] is False


def test_alias_left_with_the_administrator_is_handed_to_its_website(monkeypatch, api):
    api.sites[51], api.last_id = dict(SITE), 60
    update = api.sites_web_aliasdomain_update

    def no_answer(**call):
        raise LookupError('no answer')

    monkeypatch.setattr(api, 'sites_web_aliasdomain_update', no_answer)
    with pytest.raises(Fail, match='sites_web_aliasdomain_update: no answer$') as failure:
        run(monkeypatch, web_aliasdomain, **ALIAS)
    assert failure.value.result['changed'] is True and failure.value.result['domain_id'] == 61
    assert api.sites[61]['sys_groupid'] == '1'

    sent = []

    def recorded(**call):
        sent.append(call['params'])
        return update(**call)

    monkeypatch.setattr(api, 'sites_web_aliasdomain_update', recorded)
    result = run(monkeypatch, web_aliasdomain, check=True, **ALIAS)
    assert result['changed'] is True and api.sites[61]['sys_groupid'] == '1'
    result = run(monkeypatch, web_aliasdomain, **ALIAS)
    assert result['diff'] == dict(before=dict(parent_domain_id='51', sys_groupid='1'),
                                  after=dict(parent_domain_id='51', sys_groupid='2'))
    # The group is no field of the form: the update itself makes ISPConfig set it.
    assert api.sites[61]['sys_groupid'] == '2' and sent == [dict(parent_domain_id='51')]
    assert run(monkeypatch, web_aliasdomain, **ALIAS)['changed'] is False


def test_alias_is_not_moved_to_another_server(monkeypatch, api):
    api.sites[51] = dict(SITE)
    api.sites[52] = dict(SITE, domain_id='52', domain='other.example.com', server_id='2')
    run(monkeypatch, web_aliasdomain, **ALIAS)
    alias = dict(api.sites[1])
    for check in (True, False):
        with pytest.raises(Fail, match='Alias domain example.org is on another server than website other.example.com') as failure:
            run(monkeypatch, web_aliasdomain, check=check, name='example.org', website='other.example.com')
        assert failure.value.result['changed'] is False
    assert api.sites[1] == alias


def test_alias_never_touches_a_website(monkeypatch, api):
    api.sites[51] = dict(SITE)
    # The name of a website is no alias domain: nothing to delete, and ISPConfig refuses a second record of that name.
    assert run(monkeypatch, web_aliasdomain, name='app.example.com', state='absent')['changed'] is False
    assert run(monkeypatch, web_aliasdomain, name='%', state='absent')['changed'] is False
    with pytest.raises(Fail, match='sites_web_aliasdomain_add: domain_error_unique$') as failure:
        run(monkeypatch, web_aliasdomain, name='app.example.com', website='app.example.com')
    assert failure.value.result['changed'] is False
    assert api.sites == {51: SITE} and api.calls[-1] == 'logout'


def test_alias_needs_its_website(monkeypatch, api):
    for check in (True, False):
        with pytest.raises(Fail, match='ISPConfig has 0 websites named app.example.com'):
            run(monkeypatch, web_aliasdomain, check=check, **ALIAS)
    assert api.sites == {}


def test_site_create_sets_what_ispconfig_stored_differently(monkeypatch, api):
    add = api.sites_web_domain_add

    def add_like_the_server(client_id, params, readonly=None):
        new = add(client_id, params)
        # ISPConfig puts the override of its server configuration and the folders of the website into a new record.
        api.sites[new].update(allow_override='All', php_open_basedir='/var/www/clients/client%d/web%d' % (client_id, new))
        return new

    monkeypatch.setattr(api, 'sites_web_domain_add', add_like_the_server)
    wanted = dict(name='new.example.com', client_id=3, allow_override='None', log_retention=10)
    result = run(monkeypatch, web_domain, **wanted)
    site = api.sites[result['domain_id']]
    assert result['changed'] is True and api.calls.count('sites_web_domain_update') == 1
    sent = [body for method, body in api.requests if method == 'sites_web_domain_update'][0]
    assert sent['client_id'] == 0 and sent['params'] == dict(
        allow_override='None', log_retention='10', pm_max_children='10', pm_start_servers='2', pm_min_spare_servers='1',
        pm_max_spare_servers='5')
    assert (site['allow_override'], site['log_retention'], site['sys_groupid']) == ('None', '10', 'group of client 3')
    assert site['php_open_basedir'] == '/var/www/clients/client3/web%d' % result['domain_id']
    assert run(monkeypatch, web_domain, **wanted)['changed'] is False and api.calls.count('sites_web_domain_update') == 1

    # An answer without an ID does not count as a stored website.
    for answer in (False, 0, None, True):
        monkeypatch.setattr(api, 'sites_web_domain_add', lambda client_id, params, readonly=None, answer=answer: answer)
        with pytest.raises(Fail, match='sites_web_domain_add: ISPConfig answered %s and no ID' % answer) as failure:
            run(monkeypatch, web_domain, name='other.example.com', client_id=3)
        assert failure.value.result['changed'] is False and 'domain_id' not in failure.value.result


def test_site_absent_without_a_wait_only_orders_the_backups(monkeypatch, api):
    api.sites[51], api.backups, api.server_run_after = dict(SITE), {7: backup(7, 51), 8: backup(8, 51)}, 1000
    with pytest.raises(Fail, match='2 of 2 backups of website app.example.com are still there after 0 seconds') as failure:
        run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True, wait_timeout=0)
    assert failure.value.result['changed'] is True and api.pending == set((7, 8))
    assert api.sites == {51: SITE} and 'sites_web_domain_delete' not in api.calls

    # ISPConfig has deleted them in its server run: the next run has nothing to order and deletes the website.
    api.backups, api.pending = {}, set()
    del api.calls[:]
    assert run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True, wait_timeout=0)['changed'] is True
    assert api.sites == {} and 'sites_web_domain_backup' not in api.calls


def test_site_absent_stops_when_something_comes_during_the_wait(monkeypatch, api):
    monkeypatch.setattr(web_domain.time, 'sleep', lambda seconds: None)
    order = api.sites_web_domain_backup

    def order_while_a_backup_is_made(primary_id, action_type):
        api.backups[9] = backup(9, 51)
        return order(primary_id, action_type)

    def order_while_a_database_is_made(primary_id, action_type):
        api.databases[4] = dict(database_id='4', database_name='c3shop', parent_domain_id='51', database_user_id='6',
                                database_ro_user_id='0')
        return order(primary_id, action_type)

    for during, message in ((order_while_a_backup_is_made, 'got the new backups 9 while the others were deleted'),
                            (order_while_a_database_is_made, 'still has the databases c3shop, delete them first.$'),
                            (lambda primary_id, action_type: False, 'did not take the order to delete backup 7 of website')):
        api.sites[51], api.backups, api.databases, api.pending, api.reads = dict(SITE), {7: backup(7, 51)}, {}, set(), 0
        monkeypatch.setattr(api, 'sites_web_domain_backup', during)
        with pytest.raises(Fail, match=message):
            run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True)
        assert api.sites == {51: SITE} and 'sites_web_domain_delete' not in api.calls


def test_record_that_is_not_complete_is_not_read_as_nothing_there(monkeypatch, api):
    api.sites[51], api.backups = dict(SITE), {7: backup(7, 51)}
    api.database_users = {6: dict(database_user_id='6', database_user='c3shop')}
    for broken in ([None], ['c3shop'], [dict(database_id='4', database_name='c3shop')], [dict(parent_domain_id='51')]):
        monkeypatch.setattr(api, 'sites_database_get', lambda primary_id, broken=broken: broken)
        for check in (True, False):
            with pytest.raises(Fail, match='sites_database_get: ISPConfig answered with a record that lacks one of the fields'):
                run(monkeypatch, web_domain, check=check, name='app.example.com', state='absent', delete_backups=True)
            with pytest.raises(Fail, match='sites_database_get: ISPConfig answered with a record that lacks one of the fields'):
                run(monkeypatch, web_database_user, check=check, name='c3shop', state='absent')
    monkeypatch.setattr(api, 'sites_database_get', lambda primary_id: [])
    monkeypatch.setattr(api, 'sites_web_domain_backup_list', lambda site_id=None: [dict(parent_domain_id='51')])
    with pytest.raises(Fail, match='sites_web_domain_backup_list: ISPConfig answered with a record that lacks one of the fields'):
        run(monkeypatch, web_domain, name='app.example.com', state='absent', delete_backups=True)

    # The same for the website itself: an answer that is no list of websites is not "no such website".
    for answer, message in ((False, 'no list of records'), ({}, 'no list of records'), ([False], 'lacks one of the fields type, domain'),
                            ([dict(domain='app.example.com', domain_id='51')], 'lacks one of the fields type, domain'),
                            ([dict(type='vhost', domain_id='51')], 'lacks one of the fields type, domain')):
        monkeypatch.setattr(api, 'sites_web_domain_get', lambda primary_id, answer=answer: answer)
        for state in ('absent', 'present'):
            with pytest.raises(Fail, match='sites_web_domain_get: ISPConfig answered with .*%s' % message):
                run(monkeypatch, web_domain, name='app.example.com', state=state, client_id=1)
    assert api.sites == {51: SITE} and api.database_users and not api.pending
    assert not set(api.calls) & set(('sites_web_domain_delete', 'sites_web_domain_add', 'sites_database_user_delete'))


def test_deletion_that_ispconfig_does_not_confirm_is_an_error(monkeypatch, api):
    api.sites[51] = dict(SITE)
    api.databases = {4: dict(database_id='4', database_name='c3shop', parent_domain_id='510', database_user_id='7',
                             database_ro_user_id='0')}
    api.database_users = {6: dict(database_user_id='6', database_user='c3old')}
    for method, module, name in (('sites_database_delete', web_database, 'c3shop'),
                                 ('sites_database_user_delete', web_database_user, 'c3old'),
                                 ('sites_web_domain_delete', web_domain, 'app.example.com')):
        for answer in (0, False, True, None, 'no'):
            monkeypatch.setattr(api, method, lambda primary_id, answer=answer: answer)
            with pytest.raises(Fail, match='%s: ISPConfig answered %s for ID \\d+, so nothing counts as deleted.$' % (method, answer)):
                run(monkeypatch, module, name=name, state='absent')

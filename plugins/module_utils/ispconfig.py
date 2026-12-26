# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import json
import re

from ansible.module_utils.common.text.converters import to_native, to_text
from ansible.module_utils.urls import open_url


class ISPConfigError(Exception):
    pass


# ISPConfig appends the SQL statement to the text of a database error, with the stored values of the whole record.
SQL_STATEMENT = re.compile(r'\b(INSERT INTO|UPDATE|DELETE FROM) [`\w]')


def argument_spec():
    return dict(
        api_url=dict(type='str', required=True),
        api_username=dict(type='str', required=True),
        api_password=dict(type='str', required=True, no_log=True),
        validate_certs=dict(type='bool', default=True),
        timeout=dict(type='int', default=30),
    )


def fqdn(name):
    """ISPConfig stores zone and host names lower case with a trailing dot."""
    return name.lower().rstrip('.') + '.'


def text(value):
    """The panel stores a text field with CRLF line endings, a playbook gives LF and often a final line break, and
    editors drop white space at the end of a line."""
    lines = to_text('' if value is None else value).replace('\r\n', '\n').split('\n')
    return '\n'.join(line.rstrip() for line in lines).strip()


def number(answer):
    """The number ISPConfig answered with (an ID, a count of records), 0 when the answer is none."""
    try:
        return 0 if isinstance(answer, bool) else int(answer)
    except (TypeError, ValueError):
        return 0


class ISPConfigClient:
    """Session on the ISPConfig remote JSON API (remote/json.php)."""

    def __init__(self, params):
        self.params = params
        self.session_id = None

    def _post(self, method, body):
        try:
            response = open_url(
                '%s?%s' % (self.params['api_url'], method),
                data=json.dumps(body),
                headers={'Content-Type': 'application/json'},
                method='POST',
                validate_certs=self.params['validate_certs'],
                timeout=self.params['timeout'],
            )
            # json.loads takes bytes only from Python 3.6 on.
            answer = json.loads(to_text(response.read()))
        except Exception as exc:
            raise ISPConfigError('%s: %s' % (method, to_native(exc)))
        if not isinstance(answer, dict) or answer.get('code') != 'ok':
            # The API answers HTTP 200 on errors and names the reason in "message", with "<br />" or "<br>" between its parts.
            message = to_native(answer.get('message') if isinstance(answer, dict) else answer)
            if SQL_STATEMENT.search(message):
                # The statement can hold keys and passwords that are stored in the record, so none of the text is shown.
                message = 'ISPConfig reports a database error, its text with the SQL statement is not shown'
            raise ISPConfigError('%s: %s' % (method, ', '.join(part.strip() for part in re.split('<br ?/?>', message) if part.strip())))
        return answer.get('response')

    def call(self, method, **params):
        if self.session_id is None:
            self.session_id = self._post('login', dict(
                username=self.params['api_username'], password=self.params['api_password']))
        return self._post(method, dict(params, session_id=self.session_id))

    def find_zone(self, name):
        """Return the zone record (dict) or None."""
        dotted = fqdn(name)
        for origin in (dotted, dotted[:-1]):
            for zone in self.call('dns_zone_get', primary_id=dict(origin=origin)) or []:
                # A "%" in the filter makes ISPConfig match by pattern, so a row only counts with exactly this origin.
                if not isinstance(zone, dict) or (zone.get('origin') or '').lower() != origin:
                    continue
                if zone['origin'] != dotted:
                    # ISPConfig names the zone file after the stored origin minus its last character and treats
                    # another spelling as a new name, so a write could hit the files and keys of another zone.
                    raise ISPConfigError('Zone %s is stored as "%s", this module only touches the spelling "%s".'
                                         % (name, zone['origin'], dotted))
                return zone
        return None

    def find_website(self, name, required=True):
        """Return the website record (dict) of this domain. More than one is an error, none only when required."""
        domain = name.lower().rstrip('.')
        # A "%" in the filter makes ISPConfig match by pattern, so a row only counts with exactly this domain.
        sites = [site for site in self.rows('sites_web_domain_get', dict(type='vhost'), ('domain',),
                                            primary_id=dict(domain=domain, type='vhost'))
                 if to_text(site['domain']).lower() == domain]
        if len(sites) > 1 or (required and not sites):
            raise ISPConfigError('ISPConfig has %d websites named %s, this module needs exactly one.' % (len(sites), domain))
        return sites[0] if sites else None

    def rows(self, method, where, fields=(), **params):
        """Return the records a function lists, only those with exactly the values of where. Without params the
        function gets where as its filter. Every record has to have the fields of where and those named in fields."""
        answer = self.call(method, **(params or dict(primary_id=where)))
        # Without these checks an answer that is no list of complete records would read as "there are none", and a
        # deletion that waits for that would go ahead.
        if not isinstance(answer, list):
            raise ISPConfigError('%s: ISPConfig answered with no list of records.' % method)
        for row in answer:
            if not isinstance(row, dict) or any(row.get(key) is None for key in tuple(where) + tuple(fields)):
                raise ISPConfigError('%s: ISPConfig answered with a record that lacks one of the fields %s.'
                                     % (method, ', '.join(tuple(where) + tuple(fields))))
        # A "%" in a filter makes ISPConfig match by pattern, and it compares without case.
        return [row for row in answer if all(to_text(row[key]) == to_text(value) for key, value in where.items())]

    def delete(self, method, primary_id):
        """Delete the record with this ID. ISPConfig answers with the number of records it deleted."""
        answer = self.call(method, primary_id=primary_id)
        if number(answer) < 1:
            raise ISPConfigError('%s: ISPConfig answered %s for ID %s, so nothing counts as deleted.'
                                 % (method, to_native(answer), primary_id))

    def logout(self):
        if self.session_id is None:
            return
        try:
            self._post('logout', dict(session_id=self.session_id))
        except ISPConfigError:
            # The session expires on the server by itself; never hide the module result.
            pass
        self.session_id = None

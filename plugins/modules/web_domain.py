#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: web_domain
short_description: Manage the settings of a website in ISPConfig
version_added: 0.2.0
description:
  - Changes settings of an existing website (Sites > Websites) through the ISPConfig remote JSON API.
  - A setting that is not given keeps the value stored in ISPConfig.
  - The module does not create or delete websites.
author:
  - vmpr (@vmpr)
extends_documentation_fragment:
  - vmpr.ispconfig.ispconfig
attributes:
  check_mode:
    description: Can run in C(check_mode) and return changed status prediction without modifying target.
    support: full
  diff_mode:
    description: Will return details on what has changed (or possibly needs changing in C(check_mode)), when in diff mode.
    support: full
options:
  name:
    description:
      - Domain of the website.
    type: str
    required: true
    aliases: [domain]
  active:
    description:
      - Whether ISPConfig serves the website.
    type: bool
  ssl:
    description:
      - Whether the website has an HTTPS vhost.
    type: bool
  ssl_letsencrypt:
    description:
      - Whether ISPConfig gets the certificate of the website from Let's Encrypt.
    type: bool
  rewrite_to_https:
    description:
      - Whether the HTTP vhost redirects to HTTPS.
      - With the redirect on, ISPConfig writes O(apache_directives) only into the HTTPS vhost.
    type: bool
  php:
    description:
      - PHP mode of the website. Quote V(no) in YAML.
    type: str
    choices: ['no', fast-cgi, cgi, mod, suphp, php-fpm, hhvm]
  log_retention:
    description:
      - Days ISPConfig keeps the access logs of the website.
    type: int
  apache_directives:
    description:
      - Own Apache directives of the website (tab Options). The text replaces the stored one.
      - Line endings and white space around the text do not count as a difference.
      - ISPConfig refuses directives named in its C(security/apache_directives.blacklist).
      - A website that uses a directive snippet is refused, ISPConfig writes the snippet in place of this text.
    type: str
notes:
  - The remote user needs the functions C(sites_web_domain_get) and C(sites_web_domain_update).
'''

EXAMPLES = r'''
- name: Website that hands every request to a backend
  vmpr.ispconfig.web_domain:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: app.example.com
    ssl: true
    ssl_letsencrypt: true
    rewrite_to_https: true
    php: 'no'
    apache_directives: |
      ProxyPass / http://192.0.2.10:3000/
      ProxyPassReverse / http://192.0.2.10:3000/
'''

RETURN = r'''
domain_id:
  description: ID of the website in ISPConfig.
  returned: success
  type: int
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native, to_text

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import (
    ISPConfigClient, ISPConfigError, argument_spec)

SWITCHES = ('active', 'ssl', 'ssl_letsencrypt', 'rewrite_to_https')
# ISPConfig puts its own defaults in place of these fields when an update does not send them.
RESET_WHEN_NOT_SENT = ('log_retention', 'pm_max_children', 'pm_start_servers', 'pm_min_spare_servers', 'pm_max_spare_servers')


def text(value):
    """The panel stores a text field with CRLF line endings, a playbook gives LF and often a final line break."""
    return to_text('' if value is None else value).replace('\r\n', '\n').strip()


def main():
    spec = argument_spec()
    spec.update(
        name=dict(type='str', required=True, aliases=['domain']),
        active=dict(type='bool'),
        ssl=dict(type='bool'),
        ssl_letsencrypt=dict(type='bool'),
        rewrite_to_https=dict(type='bool'),
        php=dict(type='str', choices=['no', 'fast-cgi', 'cgi', 'mod', 'suphp', 'php-fpm', 'hhvm']),
        log_retention=dict(type='int'),
        apache_directives=dict(type='str'),
    )
    module = AnsibleModule(spec, supports_check_mode=True)
    p = module.params
    client = ISPConfigClient(p)
    result = dict(changed=False)
    try:
        domain = p['name'].lower().rstrip('.')
        # A "%" in the filter makes ISPConfig match by pattern, so a row only counts with exactly this domain.
        sites = [site for site in client.call('sites_web_domain_get', primary_id=dict(domain=domain, type='vhost')) or []
                 if isinstance(site, dict) and (site.get('domain') or '').lower() == domain]
        if len(sites) != 1:
            raise ISPConfigError('ISPConfig has %d websites named %s, this module needs exactly one.' % (len(sites), domain))
        site = sites[0]
        result['domain_id'] = int(site['domain_id'])
        if p['apache_directives'] is not None and int(site.get('directive_snippets_id') or 0):
            raise ISPConfigError('Website %s uses a directive snippet, ISPConfig would not write its own Apache directives.' % domain)

        after = dict((key, 'y' if p[key] else 'n') for key in SWITCHES if p[key] is not None)
        after.update((key, text(p[key])) for key in ('php', 'log_retention', 'apache_directives') if p[key] is not None)
        before = dict((key, text(site[key])) for key in after)
        result['changed'] = before != after
        result['diff'] = dict(before=before, after=after)

        if result['changed'] and not module.check_mode:
            params = dict((key, site[key]) for key in RESET_WHEN_NOT_SENT)
            params.update(after)
            # An update made for a client would hand the website to that client, so it is always made as administrator.
            client.call('sites_web_domain_update', client_id=0, primary_id=site['domain_id'], params=params)
    except ISPConfigError as exc:
        module.fail_json(msg=to_native(exc))
    finally:
        client.logout()
    module.exit_json(**result)


if __name__ == '__main__':
    main()

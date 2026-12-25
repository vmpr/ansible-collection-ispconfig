#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: web_aliasdomain
short_description: Manage an alias domain of a website in ISPConfig
version_added: 0.3.0
description:
  - Creates, changes or deletes an alias domain (Sites > Aliasdomain for website) through the ISPConfig remote JSON API.
  - An alias domain is another domain that the vhost of a website answers for. It has no folder and no settings of its
    own besides the ones here.
  - Every setting of the alias domain form has an option of the same name as its field in ISPConfig.
  - A setting that is not given keeps the stored value, on a new alias domain it gets the default of the form.
  - Alias domains with a vhost of their own (C(vhostalias)) are another kind of object and are not handled.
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
      - The alias domain.
    type: str
    required: true
    aliases: [domain]
  website:
    description:
      - Domain of the website the alias domain belongs to. The website must exist.
      - Required for O(state=present). Another website than the stored one moves the alias domain.
    type: str
  redirect_type:
    description:
      - Kind of the redirect to O(redirect_path), empty for no redirect. Quote V(no) in YAML.
    type: str
    choices: ['', 'no', R, L, 'R,L', 'R=301,L', last, break, redirect, permanent, proxy]
  redirect_path:
    description:
      - Target of the redirect, a URL or a path below the document root with a slash at both ends.
    type: str
  subdomain:
    description:
      - Auto subdomain, the names besides the alias domain that the website answers for. V(www) adds C(www.) and V(*)
        every name below it. A new alias domain gets V(www).
    type: str
    choices: [none, www, '*']
  seo_redirect:
    description:
      - Redirect between the alias domain and its subdomains, empty for none.
    type: str
    choices: ['', non_www_to_www, www_to_non_www, '*_domain_tld_to_domain_tld', '*_domain_tld_to_www_domain_tld',
              '*_to_domain_tld', '*_to_www_domain_tld']
  ssl_letsencrypt_exclude:
    description:
      - Whether the Let's Encrypt certificate of the website leaves the alias domain out.
    type: bool
  active:
    description:
      - Whether the website answers for the alias domain. A new alias domain is active.
    type: bool
  proxy_directives:
    description:
      - Own directives of the reverse proxy (nginx). The text replaces the stored one.
    type: str
  state:
    description:
      - V(present) creates the alias domain or makes it match the options, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
notes:
  - The remote user needs the functions C(sites_web_domain_get), C(sites_web_aliasdomain_get), C(sites_web_aliasdomain_add),
    C(sites_web_aliasdomain_update) and C(sites_web_aliasdomain_delete).
  - Every change of an alias domain makes ISPConfig write its website again and, when the website has a Let's Encrypt
    certificate, request the certificate again. O(ssl_letsencrypt_exclude=true) only leaves the names of the alias
    domain out of that certificate, it does not stop the request.
  - An alias domain stays on the server of its website. The module refuses to move one to a website on another server.
'''

EXAMPLES = r'''
- name: Second domain that sends every request to the www name of the website
  vmpr.ispconfig.web_aliasdomain:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: example.org
    website: example.com
    subdomain: www
    redirect_type: R=301,L
    seo_redirect: '*_to_www_domain_tld'

- name: Alias domain that is no longer used
  vmpr.ispconfig.web_aliasdomain:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: old.example.org
    state: absent
'''

RETURN = r'''
domain_id:
  description: ID of the alias domain in ISPConfig.
  returned: when the alias domain exists
  type: int
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import (
    ISPConfigClient, ISPConfigError, argument_spec, text)

REDIRECT_TYPES = ['', 'no', 'R', 'L', 'R,L', 'R=301,L', 'last', 'break', 'redirect', 'permanent', 'proxy']
SEO_REDIRECTS = ['', 'non_www_to_www', 'www_to_non_www', '*_domain_tld_to_domain_tld', '*_domain_tld_to_www_domain_tld',
                 '*_to_domain_tld', '*_to_www_domain_tld']
# The fields of the alias domain form (web_childdomain.tform.php) with the value a new alias domain gets.
SETTINGS = dict(redirect_type='', redirect_path='', subdomain='www', seo_redirect='', ssl_letsencrypt_exclude='n',
                active='y', proxy_directives='')
SWITCHES = ('ssl_letsencrypt_exclude', 'active')


def main():
    spec = argument_spec()
    spec.update(
        name=dict(type='str', required=True, aliases=['domain']),
        website=dict(type='str'),
        redirect_type=dict(type='str', choices=REDIRECT_TYPES),
        redirect_path=dict(type='str'),
        subdomain=dict(type='str', choices=['none', 'www', '*']),
        seo_redirect=dict(type='str', choices=SEO_REDIRECTS),
        ssl_letsencrypt_exclude=dict(type='bool'),
        active=dict(type='bool'),
        proxy_directives=dict(type='str'),
        state=dict(type='str', choices=['present', 'absent'], default='present'),
    )
    module = AnsibleModule(spec, supports_check_mode=True, required_if=[('state', 'present', ('website',))])
    p = module.params
    client = ISPConfigClient(p)
    result = dict(changed=False)
    try:
        domain = p['name'].lower().rstrip('.')
        # A "%" in the filter makes ISPConfig match by pattern, so a row only counts with exactly this domain.
        aliases = [row for row in client.call('sites_web_aliasdomain_get', primary_id=dict(domain=domain, type='alias')) or []
                   if isinstance(row, dict) and row.get('type') == 'alias' and (row.get('domain') or '').lower() == domain]
        if len(aliases) > 1:
            raise ISPConfigError('ISPConfig has %d alias domains named %s.' % (len(aliases), domain))
        alias = aliases[0] if aliases else None
        if alias:
            result['domain_id'] = int(alias['domain_id'])

        if p['state'] == 'absent':
            result['changed'] = alias is not None
            result['diff'] = dict(before=dict(domain=domain) if alias else {}, after={})
            if alias and not module.check_mode:
                client.call('sites_web_aliasdomain_delete', primary_id=alias['domain_id'])
        else:
            site = client.find_website(p['website'])
            after = dict((key, ('y' if p[key] else 'n') if key in SWITCHES else text(p[key]))
                         for key in SETTINGS if p[key] is not None)
            after['parent_domain_id'] = text(site['domain_id'])
            if alias and text(alias['server_id']) != text(site['server_id']):
                raise ISPConfigError('Alias domain %s is on another server than website %s, this module does not move it there.'
                                     % (domain, site['domain']))
            if alias:
                before = dict((key, text(alias[key])) for key in after)
                if text(alias['sys_groupid']) != text(site['sys_groupid']):
                    # ISPConfig hands an alias domain to the group of its website on every update. One that was created
                    # by a run that failed before its update still belongs to the administrator.
                    before['sys_groupid'], after['sys_groupid'] = text(alias['sys_groupid']), text(site['sys_groupid'])
            else:
                before, after = {}, dict(SETTINGS, domain=domain, type='alias', server_id=text(site['server_id']), **after)
            result['changed'] = before != after
            result['diff'] = dict(before=before, after=after)

            if result['changed'] and not module.check_mode:
                if alias:
                    client.call('sites_web_aliasdomain_update', client_id=0, primary_id=alias['domain_id'],
                                params=dict((key, value) for key, value in after.items() if key != 'sys_groupid'))
                else:
                    result['domain_id'] = int(client.call('sites_web_aliasdomain_add', client_id=0, params=after))
                    # ISPConfig gives a new alias domain to the administrator. On an update it hands it to the group
                    # of its website, which is what the panel does when it creates one.
                    client.call('sites_web_aliasdomain_update', client_id=0, primary_id=result['domain_id'],
                                params=dict(active=after['active']))
    except ISPConfigError as exc:
        # An alias domain the API has created is stored, also when the call after it fails.
        failure = dict(msg=to_native(exc), changed='domain_id' in result and alias is None)
        if 'domain_id' in result:
            failure['domain_id'] = result['domain_id']
        module.fail_json(**failure)
    finally:
        client.logout()
    module.exit_json(**result)


if __name__ == '__main__':
    main()

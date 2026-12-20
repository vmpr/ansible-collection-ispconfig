#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: dns_zone
short_description: Manage a DNS zone in ISPConfig
version_added: 0.1.0
description:
  - Creates, changes or deletes a primary DNS zone through the ISPConfig remote JSON API.
  - A new zone has no NS records, add them with M(vmpr.ispconfig.dns_record).
  - Deleting a zone deletes its records too.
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
      - Name of the zone, with or without the trailing dot.
    type: str
    required: true
    aliases: [origin]
  state:
    description:
      - Whether the zone exists.
    type: str
    choices: [present, absent]
    default: present
  ns:
    description:
      - Primary name server in the SOA record. Required for O(state=present).
    type: str
  mbox:
    description:
      - Mailbox of the zone contact in SOA form, for example V(hostmaster.example.com). Required for O(state=present).
    type: str
  server_id:
    description:
      - ID of the ISPConfig server that serves a new zone. An existing zone is never moved.
    type: int
    default: 1
  client_id:
    description:
      - ID of the ISPConfig client that owns a new zone, V(0) is the administrator.
      - Only used when the zone is created. An existing zone keeps its owner.
    type: int
    default: 0
  refresh:
    description: SOA refresh in seconds.
    type: int
    default: 7200
  retry:
    description: SOA retry in seconds.
    type: int
    default: 540
  expire:
    description: SOA expire in seconds.
    type: int
    default: 604800
  minimum:
    description: SOA minimum (negative caching time) in seconds.
    type: int
    default: 3600
  ttl:
    description: Default TTL of the zone in seconds.
    type: int
    default: 3600
  active:
    description:
      - Whether ISPConfig serves the zone.
    type: bool
    default: true
  dnssec:
    description:
      - Whether ISPConfig signs the zone. ISPConfig itself defaults to signing, this module does not.
      - A zone that has no signing algorithm yet gets V(ECDSAP256SHA256), the one the ISPConfig panel sets.
      - A zone that ISPConfig has already signed without a stored algorithm is refused, set the algorithm in ISPConfig.
    type: bool
    default: false
'''

EXAMPLES = r'''
- name: Zone for one host name
  vmpr.ispconfig.dns_zone:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: app.example.com
    ns: ns1.example.com
    mbox: hostmaster.example.com

- name: Remove the zone and its records
  vmpr.ispconfig.dns_zone:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: app.example.com
    state: absent
'''

RETURN = r'''
zone_id:
  description: ID of the zone in ISPConfig. Not returned for a zone that check mode would create.
  returned: when the zone exists
  type: int
'''

import time

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import (
    ISPConfigClient, ISPConfigError, argument_spec, fqdn)

# Zone fields this module compares and writes.
MANAGED = ('origin', 'ns', 'mbox', 'refresh', 'retry', 'expire', 'minimum', 'ttl', 'active', 'dnssec_wanted')


def main():
    spec = argument_spec()
    spec.update(
        name=dict(type='str', required=True, aliases=['origin']),
        state=dict(type='str', choices=['present', 'absent'], default='present'),
        ns=dict(type='str'),
        mbox=dict(type='str'),
        server_id=dict(type='int', default=1),
        client_id=dict(type='int', default=0),
        refresh=dict(type='int', default=7200),
        retry=dict(type='int', default=540),
        expire=dict(type='int', default=604800),
        minimum=dict(type='int', default=3600),
        ttl=dict(type='int', default=3600),
        active=dict(type='bool', default=True),
        dnssec=dict(type='bool', default=False),
    )
    module = AnsibleModule(spec, supports_check_mode=True, required_if=[('state', 'present', ('ns', 'mbox'))])
    p = module.params
    client = ISPConfigClient(p)
    result = dict(changed=False)
    try:
        zone = client.find_zone(p['name'])
        before, after = {}, {}
        if zone:
            result['zone_id'] = int(zone['id'])
            before = dict((key, str(zone[key])) for key in MANAGED)
        if p['state'] == 'present':
            after = dict(origin=fqdn(p['name']), ns=fqdn(p['ns']), mbox=fqdn(p['mbox']),
                         active='Y' if p['active'] else 'N', dnssec_wanted='Y' if p['dnssec'] else 'N')
            after.update((key, str(p[key])) for key in ('refresh', 'retry', 'expire', 'minimum', 'ttl'))
            if p['dnssec'] and not (zone and zone.get('dnssec_algo')):
                if zone and zone.get('dnssec_initialized') == 'Y':
                    # Keys of an algorithm that is not stored would drop out of the signed zone.
                    raise ISPConfigError('Zone %s is signed but has no DNSSEC algorithm stored, set it in ISPConfig.' % p['name'])
                # The API stores an empty algorithm when none is sent. This is the one the panel fills in.
                after['dnssec_algo'] = 'ECDSAP256SHA256'
        result['changed'] = before != after
        result['diff'] = dict(before=before, after=after)

        if result['changed'] and not module.check_mode:
            today = int(time.strftime('%Y%m%d01'))
            if not zone:
                result['zone_id'] = int(client.call(
                    'dns_zone_add', client_id=p['client_id'],
                    params=dict(after, server_id=p['server_id'], serial=today)))
            elif after:
                # The API does not raise the serial of a changed zone by itself.
                # An update made for a client would hand the zone to that client, so it is always made as administrator.
                client.call('dns_zone_update', client_id=0, primary_id=zone['id'],
                            params=dict(after, serial=max(int(zone['serial']) + 1, today)))
            else:
                client.call('dns_zone_delete', primary_id=zone['id'])
                del result['zone_id']
    except ISPConfigError as exc:
        module.fail_json(msg=to_native(exc))
    finally:
        client.logout()
    module.exit_json(**result)


if __name__ == '__main__':
    main()

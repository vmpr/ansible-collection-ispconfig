#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: dns_record
short_description: Manage the DNS records of one name and type in ISPConfig
version_added: 0.1.0
description:
  - Makes the records of one name and one type in an ISPConfig DNS zone match O(values).
  - Records of that name and type that are not listed in O(values) are deleted.
  - Every change raises the serial of the zone.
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
  zone:
    description:
      - Name of the zone that holds the records.
      - The zone must exist to add records. In check mode a missing zone counts as a change, on the assumption that
        an earlier task creates it. With O(state=absent) a missing zone is no error.
    type: str
    required: true
  name:
    description:
      - Fully qualified name of the records, with or without the trailing dot. Use the zone name for the zone apex.
    type: str
    required: true
  type:
    description:
      - Type of the records.
    type: str
    choices: [A, NS]
    required: true
  values:
    description:
      - Content of the records, one record per value. An address for V(A), a host name for V(NS).
      - Required for O(state=present).
    type: list
    elements: str
  ttl:
    description:
      - TTL of the records in seconds.
    type: int
    default: 3600
  state:
    description:
      - V(present) makes the records match O(values), V(absent) deletes all records of this name and type.
    type: str
    choices: [present, absent]
    default: present
'''

EXAMPLES = r'''
- name: Name server of the zone
  vmpr.ispconfig.dns_record:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    zone: app.example.com
    name: app.example.com
    type: NS
    values: [ns1.example.com]

- name: Address of the zone apex
  vmpr.ispconfig.dns_record:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    zone: app.example.com
    name: app.example.com
    type: A
    values: [192.0.2.10]
'''

RETURN = r''' # '''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import (
    ISPConfigClient, ISPConfigError, argument_spec, fqdn)


def main():
    spec = argument_spec()
    spec.update(
        zone=dict(type='str', required=True),
        name=dict(type='str', required=True),
        type=dict(type='str', choices=['A', 'NS'], required=True),
        values=dict(type='list', elements='str'),
        ttl=dict(type='int', default=3600),
        state=dict(type='str', choices=['present', 'absent'], default='present'),
    )
    module = AnsibleModule(spec, supports_check_mode=True, required_if=[('state', 'present', ('values',))])
    p = module.params
    api = 'dns_%s_' % p['type'].lower()
    name = fqdn(p['name'])
    wanted = []
    if p['state'] == 'present':
        wanted = sorted(set(fqdn(value) if p['type'] == 'NS' else value for value in p['values']))
    client = ISPConfigClient(p)
    result = dict(changed=False)
    accepted = []

    def write(action, **params):
        client.call(api + action, update_serial=True, **params)
        accepted.append(action)

    try:
        zone = client.find_zone(p['zone'])
        records = []
        if zone:
            records = client.call('dns_rr_get_all_by_zone', zone_id=zone['id']) or []
        elif wanted and module.check_mode:
            # A zone task of the same run has not created the zone in check mode.
            result['msg'] = 'Zone %s does not exist. Check mode assumes that an earlier task creates it.' % p['zone']
        elif wanted:
            raise ISPConfigError('Zone %s does not exist.' % p['zone'])

        keep, remove = {}, []
        for record in records:
            stored = record['name'].lower()
            if not stored.endswith('.'):
                # Records made in the panel may hold a name relative to the zone.
                stored = (stored + '.' if stored else '') + fqdn(zone['origin'])
            if record['type'] != p['type'] or stored != name:
                continue
            # Host names have no case, and an imported NS record may hold capitals.
            data = record['data'].lower() if p['type'] == 'NS' else record['data']
            if data in wanted and data not in keep:
                keep[data] = record
            else:
                remove.append(record)
        add = [value for value in wanted if value not in keep]
        update = [record for record in keep.values()
                  if str(record['ttl']) != str(p['ttl']) or record['active'] != 'Y']
        result['changed'] = bool(add or update or remove)
        result['diff'] = dict(
            before=sorted('%s ttl=%s active=%s' % (r['data'], r['ttl'], r['active']) for r in list(keep.values()) + remove),
            after=['%s ttl=%s active=Y' % (value, p['ttl']) for value in wanted],
        )

        if not module.check_mode:
            for value in add:
                write('add', client_id=0, params=dict(zone=zone['id'], name=name, data=value, ttl=p['ttl'], active='Y'))
            for record in update:
                write('update', client_id=0, primary_id=record['id'], params=dict(ttl=p['ttl'], active='Y'))
            for record in remove:
                write('delete', primary_id=record['id'])
    except ISPConfigError as exc:
        # Writes the API accepted before the failure are stored.
        module.fail_json(msg=to_native(exc), changed=bool(accepted))
    finally:
        client.logout()
    module.exit_json(**result)


if __name__ == '__main__':
    main()

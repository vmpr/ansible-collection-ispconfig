#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: web_database_user
short_description: Delete a database user in ISPConfig
version_added: 0.4.0
description:
  - Deletes a database user (Sites > Database Users) through the ISPConfig remote JSON API.
  - The module does not create or change database users yet.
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
      - Name of the database user the way ISPConfig shows it, with its prefix. Upper and lower case count.
    type: str
    required: true
    aliases: [database_user]
  state:
    description:
      - V(absent) deletes the database user.
    type: str
    required: true
    choices: [absent]
notes:
  - The remote user needs the functions C(sites_database_user_get), C(sites_database_user_delete) and
    C(sites_database_get).
  - The module refuses to delete a user that a database still uses, like the panel. The API itself would delete it
    and leave the database without a user. Delete the database first with M(vmpr.ispconfig.web_database).
  - ISPConfig drops every login of that name on the database server a little later (usually within a minute).
  - In check mode nothing is deleted, so a user whose database an earlier task would delete is still in use. The
    module then reports the change with a warning instead of failing.
'''

EXAMPLES = r'''
- name: Database user of a website that is no longer used
  vmpr.ispconfig.web_database_user:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: c3shop
    state: absent
'''

RETURN = r'''
database_user_id:
  description: ID of the database user in ISPConfig. After a deletion the ID it had.
  returned: when the database user exists or was deleted
  type: int
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import ISPConfigClient, ISPConfigError, argument_spec


def main():
    spec = argument_spec()
    spec.update(
        name=dict(type='str', required=True, aliases=['database_user']),
        state=dict(type='str', required=True, choices=['absent']),
    )
    module = AnsibleModule(spec, supports_check_mode=True)
    p = module.params
    client = ISPConfigClient(p)
    result = dict(changed=False, diff=dict(before={}, after={}))
    try:
        users = client.rows('sites_database_user_get', dict(database_user=p['name']), ('database_user_id',))
        if len(users) > 1:
            raise ISPConfigError('ISPConfig has %d database users named %s.' % (len(users), p['name']))
        if users:
            user_id = users[0]['database_user_id']
            result.update(changed=True, database_user_id=int(user_id))
            result['diff']['before'] = dict(database_user=p['name'])
            databases = sorted(set(to_native(row.get('database_name')) for column in ('database_user_id', 'database_ro_user_id')
                                   for row in client.rows('sites_database_get', {column: user_id}, ('database_name',))))
            if databases:
                message = 'Database user %s is still used by the databases %s, delete them first.' % (p['name'], ', '.join(databases))
                if not module.check_mode:
                    raise ISPConfigError(message)
                module.warn(message + ' Nothing is deleted in check mode, a real run only deletes the user once they are gone.')
            if not module.check_mode:
                client.delete('sites_database_user_delete', user_id)
    except ISPConfigError as exc:
        module.fail_json(msg=to_native(exc))
    finally:
        client.logout()
    module.exit_json(**result)


if __name__ == '__main__':
    main()

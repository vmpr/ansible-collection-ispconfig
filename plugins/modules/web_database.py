#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type

DOCUMENTATION = r'''
---
module: web_database
short_description: Delete a database of a website in ISPConfig
version_added: 0.4.0
description:
  - Deletes a database (Sites > Databases) through the ISPConfig remote JSON API.
  - The module does not create or change databases yet.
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
      - Name of the database the way ISPConfig shows it, with its prefix. Upper and lower case count.
    type: str
    required: true
    aliases: [database_name]
  state:
    description:
      - V(absent) deletes the database.
    type: str
    required: true
    choices: [absent]
notes:
  - The remote user needs the functions C(sites_database_get) and C(sites_database_delete).
  - ISPConfig drops the database on the database server a little later (usually within a minute). The data is gone
    then, only the backups ISPConfig made of it stay until they are deleted with the website
    (M(vmpr.ispconfig.web_domain) with O(vmpr.ispconfig.web_domain#module:delete_backups)).
  - The database user stays in ISPConfig. ISPConfig drops its login on the database server with the database, unless
    another active database of ISPConfig uses that user. Rights that login has outside ISPConfig go with it.
    Delete the user with M(vmpr.ispconfig.web_database_user).
'''

EXAMPLES = r'''
- name: Database of a website that is no longer used
  vmpr.ispconfig.web_database:
    api_url: https://panel.example.com:8080/remote/json.php
    api_username: ansible
    api_password: "{{ ispconfig_remote_password }}"
    name: c3shop
    state: absent
'''

RETURN = r'''
database_id:
  description: ID of the database in ISPConfig. After a deletion the ID it had.
  returned: when the database exists or was deleted
  type: int
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_native

from ansible_collections.vmpr.ispconfig.plugins.module_utils.ispconfig import ISPConfigClient, ISPConfigError, argument_spec


def main():
    spec = argument_spec()
    spec.update(
        name=dict(type='str', required=True, aliases=['database_name']),
        state=dict(type='str', required=True, choices=['absent']),
    )
    module = AnsibleModule(spec, supports_check_mode=True)
    p = module.params
    client = ISPConfigClient(p)
    result = dict(changed=False, diff=dict(before={}, after={}))
    try:
        databases = client.rows('sites_database_get', dict(database_name=p['name']), ('database_id',))
        if len(databases) > 1:
            raise ISPConfigError('ISPConfig has %d databases named %s.' % (len(databases), p['name']))
        if databases:
            result.update(changed=True, database_id=int(databases[0]['database_id']))
            result['diff']['before'] = dict(database_name=p['name'])
            if not module.check_mode:
                client.delete('sites_database_delete', databases[0]['database_id'])
    except ISPConfigError as exc:
        module.fail_json(msg=to_native(exc))
    finally:
        client.logout()
    module.exit_json(**result)


if __name__ == '__main__':
    main()

# -*- coding: utf-8 -*-
# Copyright (c) 2026, vmpr
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function
__metaclass__ = type


class ModuleDocFragment(object):
    DOCUMENTATION = r'''
options:
  api_url:
    description:
      - URL of the ISPConfig remote JSON API, for example V(https://panel.example.com:8080/remote/json.php).
    type: str
    required: true
  api_username:
    description:
      - Name of an ISPConfig remote user (System > Remote Users).
      - The user needs the functions of what is managed, for DNS the zone functions and those of every record type.
    type: str
    required: true
  api_password:
    description:
      - Password of the remote user.
    type: str
    required: true
  validate_certs:
    description:
      - Whether to verify the TLS certificate of the API.
    type: bool
    default: true
  timeout:
    description:
      - Timeout of one API request in seconds.
    type: int
    default: 30
notes:
  - ISPConfig stores a change at once and applies it to the server a little later (usually within a minute).
  - The remote API must be enabled on the ISPConfig server and the remote user may be limited to source addresses.
  - Give internationalised domain names in their ASCII form (punycode, V(xn--...)). ISPConfig converts such names when
    it stores them, the modules do not.
'''
